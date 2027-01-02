package kz.halaldamu.ocr

import android.graphics.Bitmap
import android.graphics.Matrix
import android.os.SystemClock
import android.util.Log
import com.google.mlkit.vision.common.InputImage
import expo.modules.camera.analyzers.FrameTap
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import expo.modules.kotlin.records.Field
import expo.modules.kotlin.records.Record
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger

class OverlayMeta : Record {
  @Field var id: String = ""
  @Field var tone: String = "searching"
  @Field var label: String = ""
  @Field var hidden: Boolean = false
}

private const val MAX_LINES = 8
private const val FAST_GAP_MS = 220L  // латын OCR тынысы: ML Kit трекингін тежемеу үшін
private const val DEEP_GAP_MS = 450L  // кирилл/қазақша ONNX OCR тынысы (фондық басымдықпен)
private const val FIND_GAP_MS = 0L    // findBusy өзі 1 кадрды шектейді — артық 28 мс кідіріссіз толық 30 FPS!
private const val JS_NOTIFY_MS = 80L  // JS-ке статус/карта жаңарту (~12 Гц), 60–120 FPS оверлей бөлек
private const val CROP_SIDE = 640     // серверге баратын қиындының ұзын жағы
private const val CROP_WAIT_MS = 280L // қол тоқтағанын тез күтеміз

/**
 * Төрт тәуелсіз ағын, бірін-бірі бөгемейді:
 *  0) ProductFinder (Google ML Kit STREAM_MODE): нөлдік көшірулі InputImage -> C++ trackingId -> OverlayStore (60 FPS Canvas);
 *  1) BarcodeAnalyzer (expo-camera): штрих-код координаттары -> OverlayStore (60 FPS Canvas);
 *  2) LatinReader (ML Kit Text): жылдам латын жазуы (фондық басымдық);
 *  3) Ocr (PaddleOCR ONNX): кирилл және қазақша жазу (фондық басымдық).
 */
class HalalOcrModule : Module() {
  /** Bitmap қажет болған сәтте (тек OCR не серверге қиынды) бір кадрды бөліседі. */
  private class Shot(val id: Int, val bitmap: Bitmap, val rotation: Int, uses: Int) {
    private val left = AtomicInteger(uses)
    fun done() { if (left.decrementAndGet() == 0) bitmap.recycle() }
  }

  private fun bgExecutor() = Executors.newSingleThreadExecutor { r ->
    Thread {
      android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_BACKGROUND)
      r.run()
    }
  }

  private val fastWorker = bgExecutor()
  private val deepWorker = bgExecutor()
  private val cropWorker = Executors.newSingleThreadExecutor()

  private val findBusy = AtomicBoolean(false)
  private val fastBusy = AtomicBoolean(false)
  private val deepBusy = AtomicBoolean(false)
  @Volatile private var findAt = 0L
  @Volatile private var fastAt = 0L
  @Volatile private var deepAt = 0L
  @Volatile private var notifyAt = 0L
  @Volatile private var lastIds: Set<String> = emptySet()
  @Volatile private var findOff = false
  @Volatile private var fastOff = false
  @Volatile private var active = false

  private val wanted = ConcurrentHashMap<String, Long>()
  private var shotId = 0
  private var turn = 0
  private var finder: ProductFinder? = null
  private var ocr: Ocr? = null
  private var latin: LatinReader? = null

  private fun engine(): Ocr = ocr ?: Ocr(requireNotNull(appContext.reactContext)).also { ocr = it }
  private fun fast(): LatinReader = latin ?: LatinReader().also { latin = it }
  private fun productFinder(): ProductFinder = finder ?: ProductFinder().also { finder = it }

  private fun problem(stage: String, e: Throwable) {
    Log.e("HalalOcr", "$stage failed", e)
    runCatching { if (active) sendEvent("onProblem", mapOf("stage" to stage, "message" to "${e.javaClass.simpleName}: ${e.message}".take(160))) }
  }

  private fun upright(b: Bitmap, rotation: Int): Bitmap =
    if (rotation == 0) b else Bitmap.createBitmap(b, 0, 0, b.width, b.height, Matrix().apply { postRotate(rotation.toFloat()) }, true)

  private fun result(reader: String, shot: Int, w: Int, h: Int, lines: List<Line>, ms: Long) = mapOf(
    "reader" to reader, "shot" to shot, "width" to w, "height" to h, "ms" to ms.toInt(),
    "lines" to lines.map { mapOf("text" to it.text, "score" to it.score, "height" to it.height, "corners" to it.corners.toList()) }
  )

  private fun readFast(s: Shot) = fastWorker.execute {
    try {
      val t = SystemClock.elapsedRealtime()
      val turned = s.rotation == 90 || s.rotation == 270
      val lines = fast().read(s.bitmap, s.rotation).sortedByDescending { it.height }.take(24)
      if (active) sendEvent("onText", result("fast", s.id, if (turned) s.bitmap.height else s.bitmap.width, if (turned) s.bitmap.width else s.bitmap.height, lines, SystemClock.elapsedRealtime() - t))
    } catch (e: Throwable) {
      Log.e("HalalOcr", "fast reader failed", e)
      fastOff = true
    } finally {
      s.done(); fastAt = SystemClock.elapsedRealtime() + FAST_GAP_MS; fastBusy.set(false)
    }
  }

  private fun readDeep(s: Shot) = deepWorker.execute {
    try {
      val t = SystemClock.elapsedRealtime()
      val frame = upright(s.bitmap, s.rotation)
      val lines = if (turn++ % 2 == 0) engine().readCenter(frame, 0.5f, 736, MAX_LINES) else engine().read(frame, 512, MAX_LINES)
      if (active) sendEvent("onText", result("deep", s.id, frame.width, frame.height, lines, SystemClock.elapsedRealtime() - t))
      if (frame !== s.bitmap) frame.recycle()
    } catch (e: Throwable) {
      problem("read", e)
    } finally {
      s.done(); deepAt = SystemClock.elapsedRealtime() + DEEP_GAP_MS; deepBusy.set(false)
    }
  }

  /** Google ML Kit STREAM_MODE: нөлдік көшірулі InputImage -> тікелей натив 60 FPS оверлей. */
  private fun onStreamImage(image: InputImage, w: Int, h: Int, release: () -> Unit): Boolean {
    if (!active || findOff || SystemClock.elapsedRealtime() < findAt) return false
    if (!findBusy.compareAndSet(false, true)) return false
    val t = SystemClock.elapsedRealtime()
    try {
      productFinder().process(
        image, w, h,
        onDone = { list ->
          if (!active) return@process
          OverlayStore.updateStreamObjects(list, w, h)
          val now = SystemClock.elapsedRealtime()
          val ids = list.map { it.id }.toSet()
          if (ids != lastIds || now - notifyAt >= JS_NOTIFY_MS) {
            lastIds = ids
            notifyAt = now
            sendEvent("onProducts", mapOf(
              "ms" to (now - t).toInt(),
              "width" to w,
              "height" to h,
              "items" to list.map { mapOf("id" to it.id, "l" to it.l, "t" to it.t, "r" to it.r, "b" to it.b) }
            ))
          }
        },
        onError = { e ->
          findOff = true
          problem("find", e)
        },
        onComplete = {
          findAt = SystemClock.elapsedRealtime() + FIND_GAP_MS
          findBusy.set(false)
          release()
        }
      )
      return true
    } catch (e: Throwable) {
      findOff = true
      findBusy.set(false)
      problem("find", e)
      return false
    }
  }

  private fun cropsDue(): List<String> {
    if (wanted.isEmpty()) return emptyList()
    val now = SystemClock.elapsedRealtime()
    val out = ArrayList<String>()
    for ((id, since) in wanted) {
      if (OverlayStore.rectOf(id) != null && (OverlayStore.isCalm(id) || now - since > CROP_WAIT_MS)) {
        out.add(id)
      }
    }
    return out
  }

  private fun cutOut(s: Shot, ids: List<String>) = cropWorker.execute {
    try {
      val frame = upright(s.bitmap, s.rotation)
      for (id in ids) {
        val rect = OverlayStore.rectOf(id) ?: continue
        val padX = (rect[2] - rect[0]) * 0.06f
        val padY = (rect[3] - rect[1]) * 0.06f
        val x0 = ((rect[0] - padX) * frame.width).toInt().coerceIn(0, frame.width - 2)
        val y0 = ((rect[1] - padY) * frame.height).toInt().coerceIn(0, frame.height - 2)
        val x1 = ((rect[2] + padX) * frame.width).toInt().coerceIn(x0 + 1, frame.width)
        val y1 = ((rect[3] + padY) * frame.height).toInt().coerceIn(y0 + 1, frame.height)
        val cut = Bitmap.createBitmap(frame, x0, y0, x1 - x0, y1 - y0)
        val k = minOf(1f, CROP_SIDE.toFloat() / maxOf(cut.width, cut.height))
        val out = Bitmap.createScaledBitmap(cut, maxOf(1, (cut.width * k).toInt()), maxOf(1, (cut.height * k).toInt()), true)
        val buf = java.io.ByteArrayOutputStream()
        out.compress(Bitmap.CompressFormat.JPEG, 75, buf)
        if (active) sendEvent("onCrop", mapOf("id" to id, "jpeg" to android.util.Base64.encodeToString(buf.toByteArray(), android.util.Base64.NO_WRAP)))
        if (out !== cut) out.recycle()
        if (cut !== frame) cut.recycle()
      }
      if (frame !== s.bitmap) frame.recycle()
    } catch (e: Throwable) {
      Log.e("HalalOcr", "crop failed", e)
    } finally {
      s.done()
    }
  }

  private fun fastReady() = !fastOff && !fastBusy.get() && SystemClock.elapsedRealtime() >= fastAt
  private fun deepReady() = !deepBusy.get() && SystemClock.elapsedRealtime() >= deepAt

  private fun halt() {
    active = false
    FrameTap.onImage = null
    FrameTap.onBarcode = null
    FrameTap.wants = { false }
    FrameTap.onFrame = null
    wanted.clear()
    lastIds = emptySet()
    OverlayStore.clear()
  }

  override fun definition() = ModuleDefinition {
    Name("HalalOcr")
    Events("onText", "onProducts", "onCrop", "onProblem")

    View(ScannerOverlayView::class) {
      Prop("safeTop") { view: ScannerOverlayView, v: Float? ->
        view.setSafeTopDp(v ?: 96f)
      }
    }

    Function("start") {
      active = true
      lastIds = emptySet()
      OverlayStore.clear()
      deepWorker.execute { runCatching { engine() }.onFailure { problem("model", it) } }
      FrameTap.onImage = { image, w, h, release -> onStreamImage(image, w, h, release) }
      FrameTap.onBarcode = { code, l, t, r, b, w, h -> if (active) OverlayStore.updateBarcode(code, l, t, r, b, w, h) }
      FrameTap.wants = { active && (fastReady() || deepReady() || cropsDue().isNotEmpty()) }
      FrameTap.onFrame = { bitmap, rotation ->
        val f = fastReady() && fastBusy.compareAndSet(false, true)
        val d = deepReady() && deepBusy.compareAndSet(false, true)
        val due = cropsDue()
        due.forEach { wanted.remove(it) }
        val uses = listOf(f, d, due.isNotEmpty()).count { it }
        if (uses > 0) {
          val s = Shot(++shotId, bitmap, rotation, uses)
          if (due.isNotEmpty()) cutOut(s, due)
          if (f) readFast(s)
          if (d) readDeep(s)
        } else {
          bitmap.recycle()
        }
      }
    }

    Function("stop") { halt() }

    /** 60 FPS натив оверлейдегі ұяшықтардың түсі, мәтіні мен көрінуін жаңартады (тек статус өзгергенде). */
    Function("syncMeta") { items: List<OverlayMeta> ->
      OverlayStore.syncMeta(items)
    }

    /** Жеке OCR бренд не жақыннан түсірілген тауар ұяшығын натив оверлейге орнатады (0..1). */
    Function("setBox") { id: String, l: Float, t: Float, r: Float, b: Float, fw: Int, fh: Int, ttlMs: Int ->
      OverlayStore.setManualBox(id, l, t, r, b, fw, fh, ttlMs.toLong())
    }

    Function("drop") { id: String ->
      wanted.remove(id)
      OverlayStore.drop(id)
    }

    Function("crop") { id: String ->
      wanted[id] = SystemClock.elapsedRealtime()
      Unit
    }

    OnDestroy {
      halt()
      fastWorker.shutdown()
      deepWorker.shutdown()
      cropWorker.shutdown()
      finder?.close()
      latin?.close()
    }
  }
}
