package kz.halaldamu.ocr

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Matrix
import android.graphics.Paint
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sin

/** Мәтін жолы: төрт бұрышы (upright кадр пиксельдерімен), мәтіні және сенімділігі. */
class Line(val corners: FloatArray, val height: Float, val text: String, val score: Float)

/** PP-OCRv5 mobile: 1) жазу тұрған жерлерді табады, 2) әр жолды оқиды. Бір ағыннан ғана шақырылады. */
class Ocr(context: Context) {
  private val env = OrtEnvironment.getEnvironment()
  private val det: OrtSession
  private val rec: OrtSession
  private val dict: List<String>
  private val paint = Paint(Paint.FILTER_BITMAP_FLAG)

  init {
    val options = OrtSession.SessionOptions().apply {
      setIntraOpNumThreads(4)
      addConfigEntry("session.intra_op.allow_spinning", "0") // бос ағындар процессорды қыздырмасын
    }
    fun asset(name: String) = context.assets.open("ocr/$name").use { it.readBytes() }
    det = env.createSession(asset("det.onnx"), options)
    rec = env.createSession(asset("rec.onnx"), options)
    dict = listOf("") + String(asset("dict.txt"), Charsets.UTF_8).split("\n") + listOf(" ")
  }

  fun read(frame: Bitmap, side: Int = 960, maxLines: Int = 16): List<Line> =
    detect(frame, side).sortedByDescending { it.second }.take(maxLines).mapNotNull { (q, h) ->
      val (text, score) = recognize(frame, q)
      if (text.isBlank()) null else Line(q, h, text, score)
    }

  /** Кадрдың ортасын кішірейтпей оқиды: алыстағы ұсақ жазу осылай көрінеді. */
  fun readCenter(frame: Bitmap, part: Float, side: Int, maxLines: Int): List<Line> {
    val w = (frame.width * part).toInt(); val h = (frame.height * part).toInt()
    val x = (frame.width - w) / 2; val y = (frame.height - h) / 2
    val crop = Bitmap.createBitmap(frame, x, y, w, h)
    val lines = read(crop, side, maxLines)
    if (crop !== frame) crop.recycle()
    return lines.map { l -> Line(FloatArray(8) { i -> l.corners[i] + if (i % 2 == 0) x else y }, l.height, l.text, l.score) }
  }

  private fun tensor(b: Bitmap, mean: FloatArray, std: FloatArray): OnnxTensor {
    val w = b.width; val h = b.height; val n = w * h
    val px = IntArray(n); b.getPixels(px, 0, w, 0, 0, w, h)
    val buf: FloatBuffer = ByteBuffer.allocateDirect(n * 3 * 4).order(ByteOrder.nativeOrder()).asFloatBuffer()
    // Модельдер BGR ретімен үйретілген.
    for (i in 0 until n) {
      val p = px[i]
      buf.put(i, (Color.blue(p) / 255f - mean[0]) / std[0])
      buf.put(n + i, (Color.green(p) / 255f - mean[1]) / std[1])
      buf.put(2 * n + i, (Color.red(p) / 255f - mean[2]) / std[2])
    }
    return OnnxTensor.createTensor(env, buf, longArrayOf(1, 3, h.toLong(), w.toLong()))
  }

  private fun detect(frame: Bitmap, side: Int): List<Pair<FloatArray, Float>> {
    val s = side.toFloat() / max(frame.width, frame.height)
    val w = max(32, (frame.width * s / 32).roundToInt() * 32)
    val h = max(32, (frame.height * s / 32).roundToInt() * 32)
    val small = Bitmap.createScaledBitmap(frame, w, h, true)
    val prob = FloatArray(w * h)
    tensor(small, DET_MEAN, DET_STD).use { x ->
      det.run(mapOf(det.inputNames.first() to x)).use { (it.get(0) as OnnxTensor).floatBuffer.get(prob) }
    }
    if (small !== frame) small.recycle()

    val kx = frame.width.toFloat() / w; val ky = frame.height.toFloat() / h
    val seen = BooleanArray(w * h); val queue = IntArray(w * h)
    val out = ArrayList<Pair<FloatArray, Float>>()
    for (start in prob.indices) {
      if (seen[start] || prob[start] <= 0.3f) continue
      var head = 0; var tail = 0
      queue[tail++] = start; seen[start] = true
      var sum = 0.0; var sx = 0.0; var sy = 0.0
      while (head < tail) {
        val i = queue[head++]; val x = i % w; val y = i / w
        sum += prob[i]; sx += x; sy += y
        for (dy in -1..1) for (dx in -1..1) {
          val nx = x + dx; val ny = y + dy
          if (nx < 0 || ny < 0 || nx >= w || ny >= h) continue
          val j = ny * w + nx
          if (!seen[j] && prob[j] > 0.3f) { seen[j] = true; queue[tail++] = j }
        }
      }
      if (tail < 24 || sum / tail < 0.55) continue
      val cx = sx / tail; val cy = sy / tail
      var xx = 0.0; var yy = 0.0; var xy = 0.0
      for (k in 0 until tail) { val dx = queue[k] % w - cx; val dy = queue[k] / w - cy; xx += dx * dx; yy += dy * dy; xy += dx * dy }
      val a = 0.5 * atan2(2 * xy, xx - yy); val c = cos(a); val sn = sin(a)
      var u0 = 0.0; var u1 = 0.0; var v0 = 0.0; var v1 = 0.0
      for (k in 0 until tail) {
        val dx = queue[k] % w - cx; val dy = queue[k] / w - cy
        val u = dx * c + dy * sn; val v = -dx * sn + dy * c
        u0 = min(u0, u); u1 = max(u1, u); v0 = min(v0, v); v1 = max(v1, v)
      }
      u0 -= .5; u1 += .5; v0 -= .5; v1 += .5
      val long = u1 - u0; val thick = v1 - v0
      if (min(long, thick) < 4) continue
      val d = long * thick * 1.6 / (2 * (long + thick)) // DB «unclip»
      u0 -= d; u1 += d; v0 -= d; v1 += d
      val q = FloatArray(8)
      val us = doubleArrayOf(u0, u1, u1, u0); val vs = doubleArrayOf(v0, v0, v1, v1)
      for (k in 0..3) {
        q[2 * k] = ((cx + us[k] * c - vs[k] * sn) * kx).toFloat()
        q[2 * k + 1] = ((cy + us[k] * sn + vs[k] * c) * ky).toFloat()
      }
      out.add(q to Math.hypot((q[6] - q[0]).toDouble(), (q[7] - q[1]).toDouble()).toFloat())
    }
    return out
  }

  private fun recognize(frame: Bitmap, q: FloatArray): Pair<String, Float> {
    val lw = Math.hypot((q[2] - q[0]).toDouble(), (q[3] - q[1]).toDouble())
    val lh = Math.hypot((q[6] - q[0]).toDouble(), (q[7] - q[1]).toDouble())
    if (min(lw, lh) < 6) return "" to 0f
    val w = (lw * 48 / lh).roundToInt().coerceIn(48, 1200)
    val m = Matrix().apply { setPolyToPoly(q, 0, floatArrayOf(0f, 0f, w.toFloat(), 0f, w.toFloat(), 48f, 0f, 48f), 0, 4) }
    val crop = Bitmap.createBitmap(w, 48, Bitmap.Config.ARGB_8888)
    Canvas(crop).drawBitmap(frame, m, paint)
    val text = StringBuilder(); var sum = 0f; var count = 0
    tensor(crop, HALF, HALF).use { x ->
      rec.run(mapOf(rec.inputNames.first() to x)).use { r ->
        val t = r.get(0) as OnnxTensor
        val steps = t.info.shape[1].toInt(); val classes = t.info.shape[2].toInt()
        val p = FloatArray(steps * classes); t.floatBuffer.get(p)
        var last = 0
        for (s in 0 until steps) {
          var best = 0; var bp = p[s * classes]
          for (k in 1 until classes) if (p[s * classes + k] > bp) { bp = p[s * classes + k]; best = k }
          if (best != 0 && best != last) { text.append(dict.getOrElse(best) { "" }); sum += bp; count++ }
          last = best
        }
      }
    }
    crop.recycle()
    return text.toString() to (if (count > 0) sum / count else 0f)
  }

  companion object {
    private val DET_MEAN = floatArrayOf(.485f, .456f, .406f)
    private val DET_STD = floatArrayOf(.229f, .224f, .225f)
    private val HALF = floatArrayOf(.5f, .5f, .5f)
  }
}
