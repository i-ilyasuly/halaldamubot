package kz.halaldamu.ocr

import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.objects.ObjectDetection
import com.google.mlkit.vision.objects.defaults.ObjectDetectorOptions

/** Google ML Kit STREAM_MODE трекерінің бір тауары (0..1 тік кадр координаттары + тұрақты trackingId). */
data class TrackedObject(val id: String, val l: Float, val t: Float, val r: Float, val b: Float)

/**
 * Google ML Kit Object Detection STREAM_MODE:
 * C++ тіліндегі дайын көп-нысанды трекер (trackingId), кадрды Bitmap-қа көшірмей (zero-copy InputImage) 30 FPS жұмыс істейді.
 */
class ProductFinder {
  private val client = ObjectDetection.getClient(
    ObjectDetectorOptions.Builder()
      .setDetectorMode(ObjectDetectorOptions.STREAM_MODE)
      .enableMultipleObjects()
      .build()
  )

  fun process(
    image: InputImage,
    w: Int,
    h: Int,
    onDone: (List<TrackedObject>) -> Unit,
    onError: (Throwable) -> Unit,
    onComplete: () -> Unit,
  ) {
    val fw = w.toFloat().coerceAtLeast(1f)
    val fh = h.toFloat().coerceAtLeast(1f)
    client.process(image)
      .addOnSuccessListener { list ->
        val out = list.mapNotNull { o ->
          val tid = o.trackingId ?: return@mapNotNull null
          val box = o.boundingBox
          val l = (box.left / fw).coerceIn(0f, 1f)
          val t = (box.top / fh).coerceIn(0f, 1f)
          val r = (box.right / fw).coerceIn(0f, 1f)
          val b = (box.bottom / fh).coerceIn(0f, 1f)
          val area = (r - l) * (b - t)
          if (area < 0.015f || area > 0.88f) return@mapNotNull null
          TrackedObject("m:$tid", l, t, r, b)
        }
        onDone(out)
      }
      .addOnFailureListener { onError(it) }
      .addOnCompleteListener { onComplete() }
  }

  fun close() = client.close()
}
