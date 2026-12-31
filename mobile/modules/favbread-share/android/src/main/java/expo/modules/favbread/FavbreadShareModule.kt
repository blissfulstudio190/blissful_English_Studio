package expo.modules.favbread

import android.content.ActivityNotFoundException
import android.content.ClipData
import android.content.Intent
import android.graphics.BitmapFactory
import android.util.Base64
import androidx.core.content.FileProvider
import expo.modules.kotlin.Promise
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import java.io.File

class FavbreadImageProvider : FileProvider()

class FavbreadShareModule : Module() {
  override fun definition() = ModuleDefinition {
    Name("FavbreadShare")
    // The page offers the story size only to an app that takes it.
    Constants("story" to true)
    AsyncFunction("share") { encoded: List<String>, promise: Promise ->
      val activity = appContext.currentActivity
      if (activity == null || encoded.size !in 1..10 || encoded.sumOf { it.length.toLong() } > 5500000L) {
        promise.resolve("failed")
        return@AsyncFunction
      }
      val folder = File(activity.cacheDir, "favbread-share")
      val files = mutableListOf<File>()
      try {
        folder.mkdirs()
        val cutoff = System.currentTimeMillis() - 3600000L
        folder.listFiles()?.filter { it.lastModified() < cutoff }?.forEach { it.delete() }
        val images = ArrayList(encoded.mapIndexed { index, data ->
          val bytes = Base64.decode(data, Base64.NO_WRAP)
          val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
          BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
          require(bounds.outMimeType == "image/jpeg" && bounds.outWidth == 1080 && (bounds.outHeight == 1350 || bounds.outHeight == 1920))
          val file = File.createTempFile("favbread-${index + 1}-", ".jpg", folder)
          files.add(file)
          file.writeBytes(bytes)
          FileProvider.getUriForFile(activity, activity.packageName + ".favbread.images", file)
        })
        val request = Intent(if (images.size == 1) Intent.ACTION_SEND else Intent.ACTION_SEND_MULTIPLE).apply {
          setPackage("com.instagram.android")
          type = "image/jpeg"
          if (images.size == 1) putExtra(Intent.EXTRA_STREAM, images.first())
          else putParcelableArrayListExtra(Intent.EXTRA_STREAM, images)
          clipData = ClipData.newUri(activity.contentResolver, "Favbread", images.first()).apply {
            images.drop(1).forEach { addItem(ClipData.Item(it)) }
          }
          addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        activity.runOnUiThread {
          try {
            check(!activity.isFinishing && !activity.isDestroyed && activity.hasWindowFocus())
            activity.startActivity(request)
            // Instagram may read after startActivity returns. Do not remove the files immediately.
            activity.mainLooper.let { android.os.Handler(it).postDelayed({ files.forEach { f -> f.delete() } }, 3600000L) }
            promise.resolve("opened")
          } catch (error: Exception) {
            files.forEach { it.delete() }
            promise.resolve(if (error is ActivityNotFoundException) "unavailable" else "failed")
          }
        }
      } catch (_: Exception) {
        files.forEach { it.delete() }
        promise.resolve("failed")
      }
    }
  }
}
