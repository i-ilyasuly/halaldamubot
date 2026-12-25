package kz.halaldamu.ocr

import android.graphics.Bitmap
import android.graphics.Matrix
import android.os.SystemClock
import android.util.Log
import expo.modules.camera.analyzers.FrameTap
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger

private const val MAX_LINES = 8
private const val FAST_GAP_MS = 60L  // оқулар арасындағы тыныс: телефон қызып кетпеуі үшін
private const val DEEP_GAP_MS = 150L
private const val FIND_GAP_MS = 180L
private const val CROP_SIDE = 640      // серверге баратын қиындының ұзын жағы
private const val CROP_WAIT_MS = 700L  // қол тоқтағанын осынша уақыт күтеміз
private const val MOVE_MS = 45L      // ұяшық орны экранға секундына ~20 рет беріледі

/**
 * Төрт бөлек жұмыс қатар жүреді, бірін-бірі күтпейді:
 *  0) ProductFinder: кез келген тауардың орнын табады;
 *  1) Tracker: әр кадр, ұяшықты тауарға жабыстырып ұстайды (оқымайды);
 *  2) LatinReader: жылдам, латын жазуы;
 *  3) Ocr: баяулау, кирилл мен қазақша; бүкіл кадр мен ортасын кезектеп оқиды.
 */
class HalalOcrModule : Module() {
  /** Екі оқырман бір кадрды бөліседі; соңғысы босатады. */
  private class Shot(val id: Int, val bitmap: Bitmap, val rotation: Int, uses: Int) {
    private val left = AtomicInteger(uses)
    fun done() { if (left.decrementAndGet() == 0) bitmap.recycle() }
  }

  private val fastWorker = Executors.newSingleThreadExecutor()
  private val deepWorker = Executors.newSingleThreadExecutor()
  private val findWorker = Executors.newSingleThreadExecutor()
  private val findBusy = AtomicBoolean(false)
  @Volatile private var findAt = 0L
  @Volatile private var findOff = false
  private var finder: ProductFinder? = null

  /** Серверге жіберілетін қиынды: JS сұрайды, анық кадр келгенде кесіледі. */
  private class Want(val id: String, val w: Float, val h: Float, val since: Long)
  private val wanted = java.util.concurrent.ConcurrentHashMap<String, Want>()
  @Volatile private var places: Map<String, Moved> = emptyMap()
  private val fastBusy = AtomicBoolean(false)
  private val deepBusy = AtomicBoolean(false)
  @Volatile private var fastAt = 0L
  @Volatile private var deepAt = 0L
  @Volatile private var active = false
  @Volatile private var fastOff = false // ML Kit бұл телефонда істемесе, екінші оқырман жалғыз жүреді
  private var shotId = 0
  private var turn = 0
  private var movedAt = 0L
  private var ocr: Ocr? = null
  private var latin: LatinReader? = null
  private val tracker = Tracker()

  private fun engine(): Ocr = ocr ?: Ocr(requireNotNull(appContext.reactContext)).also { ocr = it }
  private fun fast(): LatinReader = latin ?: LatinReader().also { latin = it }

  // Қате үнсіз қалмайды: сканер экраны оны көрсетеді.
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
      // Ортасы (алыстағы тауар) пен бүкіл кадр (жақындағы, шеттегі тауар) кезектеседі.
      val lines = if (turn++ % 2 == 0) engine().readCenter(frame, 0.5f, 736, MAX_LINES) else engine().read(frame, 512, MAX_LINES)
      if (active) sendEvent("onText", result("deep", s.id, frame.width, frame.height, lines, SystemClock.elapsedRealtime() - t))
      if (frame !== s.bitmap) frame.recycle()
    } catch (e: Throwable) {
      problem("read", e)
    } finally {
      s.done(); deepAt = SystemClock.elapsedRealtime() + DEEP_GAP_MS; deepBusy.set(false)
    }
  }

  private fun findProducts(s: Shot) = findWorker.execute {
    try {
      val t = SystemClock.elapsedRealtime()
      val f = finder ?: ProductFinder().also { finder = it }
      val small = Bitmap.createScaledBitmap(s.bitmap, s.bitmap.width / 2, s.bitmap.height / 2, true)
      val boxes = f.find(small, s.rotation)
      small.recycle()
      if (active) sendEvent("onProducts", mapOf("shot" to s.id, "ms" to (SystemClock.elapsedRealtime() - t).toInt(),
        "width" to if (s.rotation % 180 == 0) s.bitmap.width else s.bitmap.height, "height" to if (s.rotation % 180 == 0) s.bitmap.height else s.bitmap.width, "boxes" to boxes.map { it.toList() }))
    } catch (e: Throwable) {
      findOff = true
      problem("find", e)
    } finally {
      s.done(); findAt = SystemClock.elapsedRealtime() + FIND_GAP_MS; findBusy.set(false)
    }
  }

  // Қол қозғалып тұрғанда сурет бұлыңғыр: тыныш кадрды күтеміз, бірақ шексіз емес.
  private fun cropsDue(): List<Want> {
    if (wanted.isEmpty()) return emptyList()
    val now = SystemClock.elapsedRealtime(); val calm = tracker.calm()
    return wanted.values.filter { places.containsKey(it.id) && (calm || now - it.since > CROP_WAIT_MS) }
  }

  private fun cutOut(s: Shot, due: List<Want>, at: Map<String, Moved>) = findWorker.execute {
    try {
      val frame = upright(s.bitmap, s.rotation)
      for (w in due) {
        val p = at[w.id] ?: continue
        val x0 = ((p.x - w.w * .55f) * frame.width).toInt().coerceIn(0, frame.width - 2); val y0 = ((p.y - w.h * .55f) * frame.height).toInt().coerceIn(0, frame.height - 2)
        val x1 = ((p.x + w.w * .55f) * frame.width).toInt().coerceIn(x0 + 1, frame.width); val y1 = ((p.y + w.h * .55f) * frame.height).toInt().coerceIn(y0 + 1, frame.height)
        val cut = Bitmap.createBitmap(frame, x0, y0, x1 - x0, y1 - y0)
        val k = minOf(1f, CROP_SIDE.toFloat() / maxOf(cut.width, cut.height))
        val out = Bitmap.createScaledBitmap(cut, maxOf(1, (cut.width * k).toInt()), maxOf(1, (cut.height * k).toInt()), true)
        val buf = java.io.ByteArrayOutputStream()
        out.compress(Bitmap.CompressFormat.JPEG, 75, buf)
        if (active) sendEvent("onCrop", mapOf("id" to w.id, "jpeg" to android.util.Base64.encodeToString(buf.toByteArray(), android.util.Base64.NO_WRAP)))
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

  private fun findReady() = !findOff && !findBusy.get() && SystemClock.elapsedRealtime() >= findAt
  private fun fastReady() = !fastOff && !fastBusy.get() && SystemClock.elapsedRealtime() >= fastAt
  private fun deepReady() = !deepBusy.get() && SystemClock.elapsedRealtime() >= deepAt

  private fun halt() {
    active = false
    FrameTap.wants = { false }
    FrameTap.onFrame = null
    FrameTap.onLuma = null
    tracker.reset()
    wanted.clear()
    places = emptyMap()
  }

  override fun definition() = ModuleDefinition {
    Name("HalalOcr")
    Events("onText", "onMove", "onProducts", "onCrop", "onProblem")

    // Камера кадрларын оқуды бастайды/тоқтатады.
    Function("start") {
      active = true
      tracker.reset()
      deepWorker.execute { runCatching { engine() }.onFailure { problem("model", it) } }
      FrameTap.onLuma = { y, stride, w, h, rotation ->
        val moved = tracker.next(Tracker.shrink(y, stride, w, h, rotation))
        places = moved.associateBy { it.id }
        val now = SystemClock.elapsedRealtime()
        val lost = tracker.takeLost()
        lost.forEach { wanted.remove(it) }
        if (active && (lost.isNotEmpty() || (moved.isNotEmpty() && now - movedAt >= MOVE_MS))) {
          movedAt = now
          val turned = rotation == 90 || rotation == 270
          sendEvent("onMove", mapOf(
            "width" to if (turned) h else w, "height" to if (turned) w else h,
            "ids" to moved.map { it.id }, "at" to moved.flatMap { listOf(it.x, it.y) }, "lost" to lost
          ))
        }
      }
      FrameTap.wants = { active && (fastReady() || deepReady() || findReady() || cropsDue().isNotEmpty()) }
      FrameTap.onFrame = { bitmap, rotation ->
        val f = fastReady() && fastBusy.compareAndSet(false, true)
        val d = deepReady() && deepBusy.compareAndSet(false, true)
        val o = findReady() && findBusy.compareAndSet(false, true)
        val due = cropsDue()
        due.forEach { wanted.remove(it.id) }
        val uses = listOf(f, d, o, due.isNotEmpty()).count { it }
        if (uses > 0) {
          val s = Shot(++shotId, bitmap, rotation, uses)
          tracker.remember(s.id)
          if (o) findProducts(s)
          if (due.isNotEmpty()) cutOut(s, due, places)
          if (f) readFast(s)
          if (d) readDeep(s)
        }
      }
    }

    Function("stop") { halt() }

    // Табылған брендтің жазуын бақылауға алады. Координаттар сол кадрдың 0..1 үлесі.
    Function("follow") { id: String, shot: Int, box: List<Float> -> tracker.follow(id, shot, box[0], box[1], box[2], box[3]) }
    Function("drop") { id: String -> tracker.drop(id); wanted.remove(id); Unit }
    // Бақылаудағы тауардың қиындысын сұрайды (ені мен биіктігі 0..1); дайын болғанда onCrop келеді.
    Function("crop") { id: String, w: Float, h: Float -> wanted[id] = Want(id, w, h, SystemClock.elapsedRealtime()); Unit }

    OnDestroy {
      halt()
      fastWorker.shutdown()
      deepWorker.shutdown()
      findWorker.shutdown()
      finder?.close()
      latin?.close()
    }
  }
}
