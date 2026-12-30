package com.kantanji.addword

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Bundle

/**
 * Takes a text selected or shared in another app and opens KanTanJi with it,
 * as the link kantanji://addWord?text=… that src/lib/incomingText.ts reads.
 */
class AddWordActivity : Activity() {
  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)
    val text = when (intent?.action) {
      Intent.ACTION_PROCESS_TEXT -> intent.getCharSequenceExtra(Intent.EXTRA_PROCESS_TEXT)
      Intent.ACTION_SEND -> intent.getCharSequenceExtra(Intent.EXTRA_TEXT)
      else -> null
    }?.toString()?.trim()
    if (!text.isNullOrEmpty()) open(text)
    finish()
  }

  private fun open(text: String) {
    // A whole page may be selected, and an intent carries only so much.
    val link = Uri.Builder()
      .scheme("kantanji")
      .authority("addWord")
      .appendQueryParameter("text", text.take(MAX_LENGTH))
      .build()
    startActivity(
      Intent(Intent.ACTION_VIEW, link)
        .setPackage(packageName)
        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    )
  }

  private companion object {
    const val MAX_LENGTH = 1000
  }
}
