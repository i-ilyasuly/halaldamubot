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
private const val MOVE_MS = 45L      // ұяшық орны экранға секундына ~20 рет беріледі

/**
 * Үш бөлек жұмыс қатар жүреді, бірін-бірі күтпейді:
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

  private fun fastReady() = !fastOff && !fastBusy.get() && SystemClock.elapsedRealtime() >= fastAt
  private fun deepReady() = !deepBusy.get() && SystemClock.elapsedRealtime() >= deepAt

  private fun halt() {
    active = false
    FrameTap.wants = { false }
    FrameTap.onFrame = null
    FrameTap.onLuma = null
    tracker.reset()
  }

  override fun definition() = ModuleDefinition {
    Name("HalalOcr")
    Events("onText", "onMove", "onProblem")

    // Камера кадрларын оқуды бастайды/тоқтатады.
    Function("start") {
      active = true
      tracker.reset()
      deepWorker.execute { runCatching { engine() }.onFailure { problem("model", it) } }
      FrameTap.onLuma = { y, stride, w, h, rotation ->
        val moved = tracker.next(Tracker.shrink(y, stride, w, h, rotation))
        val now = SystemClock.elapsedRealtime()
        val lost = tracker.takeLost()
        if (active && (lost.isNotEmpty() || (moved.isNotEmpty() && now - movedAt >= MOVE_MS))) {
          movedAt = now
          val turned = rotation == 90 || rotation == 270
          sendEvent("onMove", mapOf(
            "width" to if (turned) h else w, "height" to if (turned) w else h,
            "ids" to moved.map { it.id }, "at" to moved.flatMap { listOf(it.x, it.y) }, "lost" to lost
          ))
        }
      }
      FrameTap.wants = { active && (fastReady() || deepReady()) }
      FrameTap.onFrame = { bitmap, rotation ->
        val f = fastReady() && fastBusy.compareAndSet(false, true)
        val d = deepReady() && deepBusy.compareAndSet(false, true)
        if (f || d) {
          val s = Shot(++shotId, bitmap, rotation, (if (f) 1 else 0) + (if (d) 1 else 0))
          tracker.remember(s.id)
          if (f) readFast(s)
          if (d) readDeep(s)
        }
      }
    }

    Function("stop") { halt() }

    // Табылған брендтің жазуын бақылауға алады. Координаттар сол кадрдың 0..1 үлесі.
    Function("follow") { id: String, shot: Int, box: List<Float> -> tracker.follow(id, shot, box[0], box[1], box[2], box[3]) }
    Function("drop") { id: String -> tracker.drop(id) }

    OnDestroy {
      halt()
      fastWorker.shutdown()
      deepWorker.shutdown()
      latin?.close()
    }
  }
}
