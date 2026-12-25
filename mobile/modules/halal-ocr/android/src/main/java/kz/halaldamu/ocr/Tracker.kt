package kz.halaldamu.ocr

import java.nio.ByteBuffer
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sqrt

/** Кішірейтілген, тік бұрылған сұр кадр. */
class Small(val w: Int, val h: Int, val px: ByteArray) {
  fun at(x: Int, y: Int) = px[y * w + x].toInt() and 255
}

class Moved(val id: String, val x: Float, val y: Float)

/**
 * Жеңіл бақылаушы: мәтін оқымайды, тек табылған жазудың кадрдан кадрға қайда жылжығанын көреді.
 * Алдымен бүкіл кадрдың жылжуы (қол қозғалысы), сосын әр ұяшықтың өз үлгісі ізделеді.
 * Координаттар 0..1 (тік кадрдың үлесі). Бір ағыннан шақырылмайды, сондықтан қулыпталған.
 */
class Tracker {
  private class Shot(val id: Int, val frame: Small, val gx: Float, val gy: Float)
  private class Track(val id: String, var x: Float, var y: Float, val hw: Int, val hh: Int, var tpl: IntArray, var miss: Int = 0)

  private var last: Small? = null
  private var gx = 0f
  private var gy = 0f
  private val shots = ArrayDeque<Shot>()
  private val tracks = LinkedHashMap<String, Track>()
  private val lost = ArrayList<String>()

  @Synchronized fun reset() { last = null; gx = 0f; gy = 0f; shots.clear(); tracks.clear(); lost.clear() }
  /** Соңғы екі кадр арасында камера дерлік қозғалмады ма (240 нүктелік кадрда). */
  @Volatile private var still = false
  fun calm() = still

  @Synchronized fun drop(id: String) { tracks.remove(id) }

  /** Жаңа кадр. Бақылаудағы ұяшықтардың жаңа орны. */
  @Synchronized fun next(cur: Small): List<Moved> {
    val prev = last
    last = cur
    if (prev == null || prev.w != cur.w || prev.h != cur.h) { tracks.clear(); shots.clear(); return emptyList() }
    val (dx, dy) = shift(prev, cur)
    gx += dx; gy += dy
    still = abs(dx) + abs(dy) <= 2
    val it = tracks.values.iterator()
    while (it.hasNext()) {
      val t = it.next()
      val px = t.x + dx; val py = t.y + dy
      val hit = find(cur, t.tpl, t.hw, t.hh, px.roundToInt(), py.roundToInt(), 4)
      if (hit != null && hit[2] >= MATCH) {
        t.x = hit[0]; t.y = hit[1]; t.miss = 0
        // Жақындағанда не бұрылғанда үлгі ескіреді: әлі сенімді кезде жаңартамыз.
        if (hit[2] < REFRESH) cut(cur, t.x.roundToInt(), t.y.roundToInt(), t.hw, t.hh)?.let { n -> t.tpl = n }
      } else {
        t.x = px; t.y = py; t.miss++
        if (t.miss > MISSES || px < 0 || py < 0 || px >= cur.w || py >= cur.h) { lost.add(t.id); it.remove() }
      }
    }
    return tracks.values.map { t -> Moved(t.id, t.x / cur.w, t.y / cur.h) }
  }

  /** Оқуға кеткен кадрды есте сақтайды: нәтиже келгенше камера жылжып кетеді. */
  @Synchronized fun remember(id: Int) {
    val f = last ?: return
    shots.addLast(Shot(id, f, gx, gy))
    while (shots.size > 6) shots.removeFirst()
  }

  /** Оқылған жазуды бақылауға алады; [cx],[cy],[w],[h] сол кадрдағы үлесі. Қазіргі кадрдан таппаса, false. */
  @Synchronized fun follow(id: String, shot: Int, cx: Float, cy: Float, w: Float, h: Float): Boolean {
    val s = shots.lastOrNull { it.id == shot } ?: return false
    val cur = last ?: return false
    val hw = (w * s.frame.w / 2).roundToInt().coerceIn(5, 36)
    val hh = (h * s.frame.h / 2).roundToInt().coerceIn(5, 36)
    val x0 = cx * s.frame.w; val y0 = cy * s.frame.h
    val tpl = cut(s.frame, x0.roundToInt(), y0.roundToInt(), hw, hh) ?: return false
    val hit = find(cur, tpl, hw, hh, (x0 + gx - s.gx).roundToInt(), (y0 + gy - s.gy).roundToInt(), 10)
    if (hit == null || hit[2] < MATCH) return false
    tracks[id] = Track(id, hit[0], hit[1], hw, hh, cut(cur, hit[0].roundToInt(), hit[1].roundToInt(), hw, hh) ?: tpl)
    return true
  }

  @Synchronized fun takeLost(): List<String> = if (lost.isEmpty()) emptyList() else ArrayList(lost).also { lost.clear() }

  private fun cut(f: Small, cx: Int, cy: Int, hw: Int, hh: Int): IntArray? {
    if (cx - hw < 0 || cy - hh < 0 || cx + hw >= f.w || cy + hh >= f.h) return null
    val out = IntArray((2 * hw + 1) * (2 * hh + 1)); var i = 0
    for (y in cy - hh..cy + hh) for (x in cx - hw..cx + hw) out[i++] = f.at(x, y)
    val m = out.average(); if (out.sumOf { (it - m) * (it - m) } / out.size < 30) return null // біртегіс жер: ұстайтын ештеңе жоқ
    return out
  }

  /** Үлгіні (cx,cy) маңынан іздейді: [x, y, ұқсастық 0..1]. Жарық өзгерсе де жұмыс істейді (ZNCC). */
  private fun find(f: Small, tpl: IntArray, hw: Int, hh: Int, cx: Int, cy: Int, r: Int): FloatArray? {
    val step = if (tpl.size > 900) 2 else 1
    val tw = 2 * hw + 1
    var n = 0; var tm = 0.0
    for (y in 0..2 * hh step step) for (x in 0 until tw step step) { tm += tpl[y * tw + x]; n++ }
    tm /= n
    var tt = 0.0
    for (y in 0..2 * hh step step) for (x in 0 until tw step step) { val d = tpl[y * tw + x] - tm; tt += d * d }
    var best = -1.0; var bx = 0; var by = 0
    for (oy in max(hh, cy - r)..min(f.h - 1 - hh, cy + r)) for (ox in max(hw, cx - r)..min(f.w - 1 - hw, cx + r)) {
      var fm = 0.0; var ff = 0.0; var tf = 0.0
      for (y in 0..2 * hh step step) {
        var p = (oy - hh + y) * f.w + ox - hw
        var q = y * tw
        for (x in 0 until tw step step) { val v = f.px[p].toInt() and 255; fm += v; ff += v * v; tf += v * (tpl[q] - tm); p += step; q += step }
      }
      val vv = ff - fm * fm / n
      val s = if (vv < 1.0 || tt < 1.0) 0.0 else tf / sqrt(vv * tt)
      if (s > best) { best = s; bx = ox; by = oy }
    }
    return if (best < 0) null else floatArrayOf(bx.toFloat(), by.toFloat(), best.toFloat())
  }

  /** Екі кадр арасындағы жалпы жылжу: алдымен сирек тормен кең, сосын дәл іздейді. */
  private fun shift(a: Small, b: Small): IntArray {
    fun cost(dx: Int, dy: Int, step: Int): Double {
      var s = 0L; var n = 0
      var y = max(0, -dy) + step / 2
      while (y < min(a.h, b.h - dy)) {
        var x = max(0, -dx) + step / 2
        while (x < min(a.w, b.w - dx)) { s += abs(a.at(x, y) - b.at(x + dx, y + dy)); n++; x += step }
        y += step
      }
      return s.toDouble() / max(1, n) + 0.02 * (abs(dx) + abs(dy)) // тең болса, жылжымаған дұрыс
    }
    var bx = 0; var by = 0; var best = cost(0, 0, 6)
    for (dy in -20..20 step 4) for (dx in -20..20 step 4) { val c = cost(dx, dy, 6); if (c < best) { best = c; bx = dx; by = dy } }
    for (st in intArrayOf(2, 1)) {
      val cx = bx; val cy = by; best = cost(cx, cy, 4)
      for (dy in -st..st step st) for (dx in -st..st step st) { val c = cost(cx + dx, cy + dy, 4); if (c < best) { best = c; bx = cx + dx; by = cy + dy } }
    }
    return intArrayOf(bx, by)
  }

  companion object {
    private const val MATCH = 0.6f
    private const val REFRESH = 0.85f
    private const val MISSES = 8

    /** Камераның жарықтық қабатынан ұзын жағы ~240 нүктелік тік кадр жасайды. */
    fun shrink(y: ByteBuffer, stride: Int, width: Int, height: Int, rotation: Int): Small {
      val s = max(1, max(width, height) / 240)
      val sw = width / s; val sh = height / s
      val turned = rotation == 90 || rotation == 270
      val w = if (turned) sh else sw; val h = if (turned) sw else sh
      val out = ByteArray(w * h); val half = s / 2
      for (j in 0 until sh) for (i in 0 until sw) {
        val a = j * s * stride + i * s; val b = a + half * stride
        val v = ((y.get(a).toInt() and 255) + (y.get(a + half).toInt() and 255) + (y.get(b).toInt() and 255) + (y.get(b + half).toInt() and 255)) shr 2
        val p = when (rotation) {
          90 -> i * w + (w - 1 - j)
          180 -> (h - 1 - j) * w + (w - 1 - i)
          270 -> (h - 1 - i) * w + j
          else -> j * w + i
        }
        out[p] = v.toByte()
      }
      return Small(w, h, out)
    }
  }
}
