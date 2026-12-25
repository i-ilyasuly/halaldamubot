package kz.halaldamu.ocr

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.net.Uri
import android.os.SystemClock
import android.util.Log
import expo.modules.camera.analyzers.FrameTap
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

// Кезектесетін өлшемдер: кішісі жылдам әрі ірі атауды жақсы оқиды, үлкені ұсақ жазуды көреді.
private val SIDES = intArrayOf(512, 736)
private const val MAX_LINES = 8
private const val GAP_MS = 120L // кадрлар арасындағы тыныс: телефон қызып кетпеуі үшін

class HalalOcrModule : Module() {
  private val worker = Executors.newSingleThreadExecutor()
  private val busy = AtomicBoolean(false)
  @Volatile private var nextAt = 0L
  @Volatile private var active = false
  private var turn = 0
  private var ocr: Ocr? = null

  private fun engine(): Ocr = ocr ?: Ocr(requireNotNull(appContext.reactContext)).also { ocr = it }

  // Қате үнсіз қалмайды: сканер экраны оны көрсетеді.
  private fun problem(stage: String, e: Throwable) {
    Log.e("HalalOcr", "$stage failed", e)
    runCatching { if (active) sendEvent("onProblem", mapOf("stage" to stage, "message" to "${e.javaClass.simpleName}: ${e.message}".take(160))) }
  }

  private fun upright(b: Bitmap, rotation: Int): Bitmap {
    if (rotation == 0) return b
    val r = Bitmap.createBitmap(b, 0, 0, b.width, b.height, Matrix().apply { postRotate(rotation.toFloat()) }, true)
    if (r !== b) b.recycle()
    return r
  }

  private fun result(b: Bitmap, lines: List<Line>, ms: Long) = mapOf(
    "width" to b.width, "height" to b.height, "ms" to ms.toInt(),
    "lines" to lines.map { mapOf("text" to it.text, "score" to it.score, "height" to it.height, "corners" to it.corners.toList()) }
  )

  override fun definition() = ModuleDefinition {
    Name("HalalOcr")
    Events("onText", "onProblem")

    // Камера кадрларын оқуды бастайды/тоқтатады.
    Function("start") {
      active = true
      worker.execute { runCatching { engine() }.onFailure { problem("model", it) } }
      FrameTap.wants = { active && !busy.get() && SystemClock.elapsedRealtime() >= nextAt }
      FrameTap.onFrame = { bitmap, rotation ->
        if (busy.compareAndSet(false, true)) {
          worker.execute {
            try {
              val t = SystemClock.elapsedRealtime()
              val frame = upright(bitmap, rotation)
              val lines = engine().read(frame, SIDES[turn++ % SIDES.size], MAX_LINES)
              if (active) sendEvent("onText", result(frame, lines, SystemClock.elapsedRealtime() - t))
              frame.recycle()
            } catch (e: Throwable) {
              problem("read", e)
            } finally {
              nextAt = SystemClock.elapsedRealtime() + GAP_MS
              busy.set(false)
            }
          }
        }
      }
    }

    Function("stop") {
      active = false
      FrameTap.wants = { false }
      FrameTap.onFrame = null
    }

    // Дайын суретті оқу (тексеру үшін).
    AsyncFunction("readFile") { uri: String ->
      val path = Uri.parse(uri).path ?: uri
      val b = requireNotNull(BitmapFactory.decodeFile(path)) { "cannot decode $path" }
      worker.submit<Map<String, Any>> {
        val t = SystemClock.elapsedRealtime()
        val lines = engine().read(b)
        result(b, lines, SystemClock.elapsedRealtime() - t)
      }.get()
    }

    OnDestroy {
      active = false
      FrameTap.wants = { false }
      FrameTap.onFrame = null
      worker.shutdown()
    }
  }
}
