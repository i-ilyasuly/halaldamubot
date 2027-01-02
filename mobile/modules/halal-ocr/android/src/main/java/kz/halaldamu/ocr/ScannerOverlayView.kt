package kz.halaldamu.ocr

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.graphics.Typeface
import android.os.SystemClock
import android.view.MotionEvent
import expo.modules.kotlin.AppContext
import expo.modules.kotlin.views.ExpoView
import kotlin.math.abs
import kotlin.math.exp
import kotlin.math.max
import kotlin.math.min

/**
 * 60–120 FPS натив Android Canvas оверлейі:
 * JS көпірінен де, React/SVG қайта сызуынан да тәуелсіз — ML Kit STREAM_MODE тауарларына
 * бұрыш жақтауы мен статус таблеткасын майдай тегіс жабыстырады.
 */
class ScannerOverlayView(context: Context, appContext: AppContext) : ExpoView(context, appContext) {
  private val dp = resources.displayMetrics.density
  private val sp = resources.displayMetrics.scaledDensity
  private var safeTopPx = 96f * dp
  private var lastDrawNs = 0L

  private val fillPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL }
  private val strokePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
    style = Paint.Style.STROKE
    strokeWidth = 4f * dp
    strokeCap = Paint.Cap.ROUND
    strokeJoin = Paint.Join.ROUND
  }
  private val pillPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
    style = Paint.Style.FILL
  }
  private val pillShadowPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
    style = Paint.Style.FILL
    color = Color.argb(46, 0, 0, 0)
  }
  private val textPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
    textSize = 12f * sp
    typeface = Typeface.create(Typeface.DEFAULT, Typeface.BOLD)
  }

  private val fillRect = RectF()
  private val pillRect = RectF()
  private val pillShadowRect = RectF()
  private val bracketPath = Path()

  init {
    setWillNotDraw(false)
    isClickable = false
    isFocusable = false
  }

  fun setSafeTopDp(v: Float) {
    safeTopPx = v.coerceAtLeast(0f) * dp
    postInvalidateOnAnimation()
  }

  override fun onTouchEvent(event: MotionEvent?): Boolean = false

  override fun onAttachedToWindow() {
    super.onAttachedToWindow()
    OverlayStore.attach(this)
  }

  override fun onDetachedFromWindow() {
    OverlayStore.detach(this)
    super.onDetachedFromWindow()
  }

  override fun onDraw(canvas: Canvas) {
    super.onDraw(canvas)
    val vw = width.toFloat()
    val vh = height.toFloat()
    if (vw <= 1f || vh <= 1f) return

    val nowNs = System.nanoTime()
    val dt = if (lastDrawNs == 0L) 0.016f else ((nowNs - lastDrawNs) / 1e9f).coerceIn(0.001f, 0.05f)
    lastDrawNs = nowNs

    val nowMs = SystemClock.elapsedRealtime()
    val fw = OverlayStore.frameW.toFloat().coerceAtLeast(1f)
    val fh = OverlayStore.frameH.toFloat().coerceAtLeast(1f)
    // CameraView FILL_CENTER (CENTER_CROP) проекциясымен дәл 1:1 сәйкес.
    val k = max(vw / fw, vh / fh)
    val ox = (vw - fw * k) * 0.5f
    val oy = (vh - fh * k) * 0.5f

    val deadzone = 0.8f * dp
    val cornerR = 14f * dp
    val maxArm = 26f * dp
    val pillR = 9f * dp
    val pillPadX = 9f * dp
    val pillPadY = 4f * dp
    val edgePad = 8f * dp
    val fm = textPaint.fontMetrics
    val textH = fm.descent - fm.ascent

    var anyAlive = false
    val it = OverlayStore.boxes.entries.iterator()
    while (it.hasNext()) {
      val b = it.next().value
      val age = nowMs - b.seenAt
      val alive = !b.hidden && age <= b.ttlMs
      val targetAlpha = if (alive) 1f else 0f
      val stepA = if (alive) dt / 0.09f else dt / 0.14f
      b.alpha = if (targetAlpha > b.alpha) min(1f, b.alpha + stepA) else max(0f, b.alpha - stepA)

      if (!alive && b.alpha <= 0.01f) {
        if (age > b.ttlMs + OverlayStore.FADE_OUT_MS) it.remove()
        continue
      }
      anyAlive = true

      val nl = b.tl * fw * k + ox
      val nt = b.tt * fh * k + oy
      val nr = b.tr * fw * k + ox
      val nb = b.tb * fh * k + oy

      if (!b.initialized) {
        b.cl = nl; b.ct = nt; b.cr = nr; b.cb = nb
        b.initialized = true
      } else {
        // Жылдамдыққа бейімделгіш тегістеу: қол тыныш болса дірілсіз, жылдам бұрса ~15 мс ішінде лезде жабысады!
        val lambda = (28f + b.speed * 55f).coerceIn(28f, 68f)
        val smooth = 1f - exp(-dt * lambda)
        if (abs(nl - b.cl) > deadzone) b.cl += (nl - b.cl) * smooth
        if (abs(nt - b.ct) > deadzone) b.ct += (nt - b.ct) * smooth
        if (abs(nr - b.cr) > deadzone) b.cr += (nr - b.cr) * smooth
        if (abs(nb - b.cb) > deadzone) b.cb += (nb - b.cb) * smooth
      }

      val bw = b.cr - b.cl
      val bh = b.cb - b.ct
      if (bw < 24f * dp || bh < 24f * dp) continue

      val color = toneColor(b.tone)
      val alphaByte = (b.alpha * 255f).toInt().coerceIn(0, 255)

      // 1) Жартылай мөлдір ішкі бояу (.16)
      fillPaint.color = color
      fillPaint.alpha = (b.alpha * 41f).toInt().coerceIn(0, 41)
      fillRect.set(b.cl, b.ct, b.cr, b.cb)
      canvas.drawRoundRect(fillRect, cornerR, cornerR, fillPaint)

      // 2) Төрт дөңгеленген бұрыш қапсырмасы (Figma / ScanCell дәл өлшемі)
      val r = min(cornerR, min(bw, bh) * 0.25f)
      val arm = min(maxArm, min(bw, bh) * 0.36f)
      val l = b.cl; val t = b.ct; val ri = b.cr; val bo = b.cb
      bracketPath.reset()
      // Сол-жоғары
      bracketPath.moveTo(l, t + arm)
      bracketPath.lineTo(l, t + r)
      bracketPath.quadTo(l, t, l + r, t)
      bracketPath.lineTo(l + arm, t)
      // Оң-жоғары
      bracketPath.moveTo(ri - arm, t)
      bracketPath.lineTo(ri - r, t)
      bracketPath.quadTo(ri, t, ri, t + r)
      bracketPath.lineTo(ri, t + arm)
      // Оң-төмен
      bracketPath.moveTo(ri, bo - arm)
      bracketPath.lineTo(ri, bo - r)
      bracketPath.quadTo(ri, bo, ri - r, bo)
      bracketPath.lineTo(ri - arm, bo)
      // Сол-төмен
      bracketPath.moveTo(l + arm, bo)
      bracketPath.lineTo(l + r, bo)
      bracketPath.quadTo(l, bo, l, bo - r)
      bracketPath.lineTo(l, bo - arm)

      strokePaint.color = color
      strokePaint.alpha = alphaByte
      canvas.drawPath(bracketPath, strokePaint)

      // 3) Статус таблеткасы (ScanLabel) — экран шетіне және Бета/статус-бар астына кірмейді.
      val label = b.label
      if (label.isNotEmpty()) {
        val tw = textPaint.measureText(label)
        val pw = tw + pillPadX * 2f
        val ph = textH + pillPadY * 2f
        val cx = (l + ri) * 0.5f
        val pl = (cx - pw * 0.5f).coerceIn(edgePad, max(edgePad, vw - edgePad - pw))
        val flip = t < safeTopPx
        val pt = if (flip) t + 8f * dp else t - 17f * dp
        pillRect.set(pl, pt, pl + pw, pt + ph)
        pillShadowRect.set(pl, pt + 2f * dp, pl + pw, pt + ph + 2f * dp)
        pillShadowPaint.alpha = (b.alpha * 46f).toInt().coerceIn(0, 46)
        canvas.drawRoundRect(pillShadowRect, pillR, pillR, pillShadowPaint)

        pillPaint.color = color
        pillPaint.alpha = alphaByte
        canvas.drawRoundRect(pillRect, pillR, pillR, pillPaint)

        textPaint.color = toneTextColor(b.tone)
        textPaint.alpha = alphaByte
        val baseY = pt + pillPadY - fm.ascent
        canvas.drawText(label, pl + pillPadX, baseY, textPaint)
      }
    }

    if (anyAlive) {
      postInvalidateOnAnimation()
    } else {
      lastDrawNs = 0L
    }
  }

  private fun toneColor(tone: String): Int = when (tone) {
    "halal" -> 0xFF44AC36.toInt()
    "soon" -> 0xFFD29B00.toInt()
    "expired" -> 0xFFDC8D37.toInt()
    "haram" -> 0xFFCD3636.toInt()
    "missing" -> 0xFF5C636A.toInt()
    else -> 0xFFFFFFFF.toInt()
  }

  private fun toneTextColor(tone: String): Int = when (tone) {
    "soon", "searching" -> 0xFF111111.toInt()
    else -> 0xFFFFFFFF.toInt()
  }
}
