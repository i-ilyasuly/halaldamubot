package kz.halaldamu.ocr

import android.os.SystemClock
import java.lang.ref.WeakReference
import java.util.concurrent.ConcurrentHashMap
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min

/**
 * Натив оверлей қоймасы: ML Kit STREAM_MODE, штрих-код және OCR координаталары JS көпірінен өтпей
 * тікелей 60–120 FPS ScannerOverlayView-ге беріледі.
 */
object OverlayStore {
  const val FADE_OUT_MS = 180L
  private const val STREAM_TTL_MS = 850L
  private const val BARCODE_TTL_MS = 700L
  private const val MAX_STREAM_BOXES = 5

  class BoxState(
    val id: String,
    @Volatile var tl: Float,
    @Volatile var tt: Float,
    @Volatile var tr: Float,
    @Volatile var tb: Float,
    @Volatile var seenAt: Long,
    @Volatile var ttlMs: Long,
    @Volatile var tone: String = "searching",
    @Volatile var label: String = "",
    @Volatile var hidden: Boolean = false,
    @Volatile var speed: Float = 1f,
  ) {
    // Тек UI ағынында (ScannerOverlayView.onDraw) қолданылады — өзара бұғаттаусыз 60–120 FPS.
    var initialized = false
    var cl = 0f
    var ct = 0f
    var cr = 0f
    var cb = 0f
    var alpha = 0f
  }

  val boxes = ConcurrentHashMap<String, BoxState>()
  @Volatile var frameW: Int = 1080
  @Volatile var frameH: Int = 1440
  @Volatile private var viewRef: WeakReference<ScannerOverlayView>? = null

  fun attach(v: ScannerOverlayView) {
    viewRef = WeakReference(v)
    wake()
  }

  fun detach(v: ScannerOverlayView) {
    if (viewRef?.get() === v) viewRef = null
  }

  fun wake() {
    viewRef?.get()?.postInvalidateOnAnimation()
  }

  fun clear() {
    boxes.clear()
    wake()
  }

  fun drop(id: String) {
    boxes.remove(id)
    wake()
  }

  /** Google ML Kit STREAM_MODE нәтижелерін тікелей жаңартады (нөлдік JS көпірі). */
  fun updateStreamObjects(list: List<TrackedObject>, w: Int, h: Int) {
    frameW = w.coerceAtLeast(1)
    frameH = h.coerceAtLeast(1)
    val now = SystemClock.elapsedRealtime()
    for (o in list.take(MAX_STREAM_BOXES)) {
      val cur = boxes[o.id]
      if (cur != null) {
        val d = abs(o.l - cur.tl) + abs(o.t - cur.tt) + abs(o.r - cur.tr) + abs(o.b - cur.tb)
        cur.speed = cur.speed * 0.4f + d * 0.6f
        cur.tl = o.l
        cur.tt = o.t
        cur.tr = o.r
        cur.tb = o.b
        cur.seenAt = now
        cur.ttlMs = STREAM_TTL_MS
      } else {
        boxes[o.id] = BoxState(o.id, o.l, o.t, o.r, o.b, now, STREAM_TTL_MS)
      }
    }
    prune(now)
    wake()
  }

  /** ML Kit BarcodeScanner координаталарын тікелей 30 FPS жаңартады. */
  fun updateBarcode(code: String, l: Float, t: Float, r: Float, b: Float, w: Int, h: Int) {
    if (code.length < 6 || code.length > 14 || !code.all { it.isDigit() }) return
    frameW = w.coerceAtLeast(1)
    frameH = h.coerceAtLeast(1)
    val now = SystemClock.elapsedRealtime()
    // Штрих-код тар жолақ: ұяшық оны әдемі қоршап тұруы үшін минималды өлшем мен жиек қосамыз.
    val cx = (l + r) * 0.5f
    val cy = (t + b) * 0.5f
    val bw = max((r - l) * 1.28f, 0.24f)
    val bh = max((b - t) * 1.75f, 0.14f)
    val nl = (cx - bw * 0.5f).coerceIn(0.01f, 0.96f)
    val nt = (cy - bh * 0.5f).coerceIn(0.01f, 0.96f)
    val nr = (cx + bw * 0.5f).coerceIn(nl + 0.03f, 0.99f)
    val nb = (cy + bh * 0.5f).coerceIn(nt + 0.03f, 0.99f)
    val id = "bc:$code"
    val cur = boxes[id]
    if (cur != null) {
      val d = abs(nl - cur.tl) + abs(nt - cur.tt) + abs(nr - cur.tr) + abs(nb - cur.tb)
      cur.speed = cur.speed * 0.4f + d * 0.6f
      cur.tl = nl; cur.tt = nt; cur.tr = nr; cur.tb = nb
      cur.seenAt = now
      cur.ttlMs = BARCODE_TTL_MS
    } else {
      boxes[id] = BoxState(id, nl, nt, nr, nb, now, BARCODE_TTL_MS)
    }
    wake()
  }

  /** Жеке OCR бренд не жақыннан түсірілген тауар ұяшығын JS-тен натив оверлейге орнатады. */
  fun setManualBox(id: String, l: Float, t: Float, r: Float, b: Float, w: Int, h: Int, ttlMs: Long) {
    if (w > 0 && h > 0) { frameW = w; frameH = h }
    val now = SystemClock.elapsedRealtime()
    val nl = l.coerceIn(0.01f, 0.96f)
    val nt = t.coerceIn(0.01f, 0.96f)
    val nr = r.coerceIn(nl + 0.03f, 0.99f)
    val nb = b.coerceIn(nt + 0.03f, 0.99f)
    val cur = boxes[id]
    if (cur != null) {
      cur.tl = nl; cur.tt = nt; cur.tr = nr; cur.tb = nb
      cur.seenAt = now
      cur.ttlMs = ttlMs
      cur.speed = 0f
    } else {
      boxes[id] = BoxState(id, nl, nt, nr, nb, now, ttlMs, speed = 0f)
    }
    wake()
  }

  /** Тек статус/мәтін өзгергенде ғана JS шақырады — координаттарға тимейді. */
  fun syncMeta(items: List<OverlayMeta>) {
    for (meta in items) {
      val cur = boxes[meta.id] ?: continue
      cur.tone = meta.tone
      cur.label = meta.label
      cur.hidden = meta.hidden
    }
    wake()
  }

  /** Серверге жіберер алдында тауар қолда тыныш тұр ма. */
  fun isCalm(id: String): Boolean {
    val cur = boxes[id] ?: return false
    return cur.speed < 0.055f
  }

  /** Натив қиынды кесу үшін тауардың соңғы нақты координатасы. */
  fun rectOf(id: String): FloatArray? {
    val cur = boxes[id] ?: return null
    return floatArrayOf(cur.tl, cur.tt, cur.tr, cur.tb)
  }

  fun prune(now: Long = SystemClock.elapsedRealtime()) {
    val it = boxes.entries.iterator()
    while (it.hasNext()) {
      val b = it.next().value
      if (now - b.seenAt > b.ttlMs + FADE_OUT_MS + 120L) it.remove()
    }
  }
}
