package com.rafael.mobile

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.AudioTrack
import android.media.MediaRecorder
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.webkit.CookieManager
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

class MainActivity : Activity() {
    private lateinit var root: LinearLayout
    private var webView: WebView? = null
    private var micButton: Button? = null
    private var status: TextView? = null
    private var voiceSocket: WebSocket? = null
    private var recorder: AudioRecord? = null
    private var recorderThread: Thread? = null
    private var player: AudioTrack? = null
    private var token = ""
    private var sessionKey = ""
    private var baseUrl = ""
    private val http = OkHttpClient.Builder().connectTimeout(5, TimeUnit.SECONDS).readTimeout(15, TimeUnit.SECONDS).build()
    private var uploadCallback: ValueCallback<Array<android.net.Uri>>? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        showLogin()
    }

    private fun showLogin() {
        root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(28, 36, 28, 28)
            setBackgroundColor(Color.rgb(0, 6, 10))
        }
        val title = TextView(this).apply {
            text = "RAFAEL MOBILE"
            textSize = 25f
            setTextColor(Color.rgb(143, 252, 255))
            gravity = Gravity.CENTER
            setPadding(0, 0, 0, 22)
        }
        val info = TextView(this).apply {
            text = "Conecte o Android ao Rafael que está rodando no PC.\n\nNo PC, abra o painel remoto e use a chave de pareamento."
            textSize = 14f
            setTextColor(Color.rgb(90, 184, 204))
            setPadding(0, 0, 0, 18)
        }
        val url = field("http://192.168.1.20:8000", "Endereço do PC")
        val key = field("ABC234", "Chave de pareamento")
        val connect = Button(this).apply {
            text = "CONECTAR AO RAFAEL"
            setTextColor(Color.BLACK)
            setBackgroundColor(Color.rgb(0, 212, 255))
            setOnClickListener { login(url.text.toString(), key.text.toString()) }
        }
        root.addView(title)
        root.addView(info)
        root.addView(url)
        root.addView(key)
        root.addView(connect)
        setContentView(root)
    }

    private fun field(value: String, hint: String): EditText = EditText(this).apply {
        setText(value)
        this.hint = hint
        setTextColor(Color.WHITE)
        setHintTextColor(Color.GRAY)
        setPadding(12, 12, 12, 12)
        root?.addView(this, LinearLayout.LayoutParams(-1, 58).apply { bottomMargin = 10 })
    }

    private fun login(rawUrl: String, rawKey: String) {
        baseUrl = rawUrl.trim().removeSuffix("/")
        val key = rawKey.trim().uppercase()
        if (!baseUrl.startsWith("http://") && !baseUrl.startsWith("https://")) {
            toast("Use http://IP:8000")
            return
        }
        if (key.length < 4) { toast("Chave inválida"); return }
        Toast.makeText(this, "Conectando…", Toast.LENGTH_SHORT).show()
        thread {
            try {
                val conn = URL("$baseUrl/login").openConnection() as HttpURLConnection
                conn.requestMethod = "POST"
                conn.connectTimeout = 5000
                conn.readTimeout = 10000
                conn.doOutput = true
                conn.setRequestProperty("Content-Type", "application/json")
                conn.outputStream.use { it.write(JSONObject().put("pin", key).toString().toByteArray()) }
                val body = conn.inputStream.bufferedReader().use { it.readText() }
                val obj = JSONObject(body)
                token = obj.getString("token")
                sessionKey = key
                runOnUiThread { openRafael() }
            } catch (e: Exception) {
                runOnUiThread { toast("Não conectou: ${e.message?.take(100)}") }
            }
        }
    }

    private fun openRafael() {
        root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Color.rgb(0, 6, 10))
        }
        status = TextView(this).apply {
            text = "● PC conectado"
            textSize = 11f
            setTextColor(Color.rgb(0, 255, 136))
            setPadding(14, 5, 14, 5)
        }
        webView = WebView(this).apply {
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.allowFileAccess = true
            settings.allowContentAccess = true
            settings.mediaPlaybackRequiresUserGesture = false
            settings.setSupportZoom(false)
            settings.builtInZoomControls = false
            settings.displayZoomControls = false
            settings.javaScriptCanOpenWindowsAutomatically = false
            settings.setSupportMultipleWindows(false)
            settings.cacheMode = android.webkit.WebSettings.LOAD_DEFAULT
            isVerticalScrollBarEnabled = false
            isHorizontalScrollBarEnabled = false
            CookieManager.getInstance().setAcceptCookie(true)
            webChromeClient = object : WebChromeClient() {
                override fun onShowFileChooser(w: WebView, cb: ValueCallback<Array<android.net.Uri>>, params: FileChooserParams): Boolean {
                    uploadCallback?.onReceiveValue(null)
                    uploadCallback = cb
                    startActivityForResult(params.createIntent(), 42)
                    return true
                }
            }
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(v: WebView, request: WebResourceRequest): Boolean = false
                override fun onPageFinished(v: WebView, url: String) {
                    if (url == "$baseUrl/login" || url == "$baseUrl/login/") {
                        val js = """
                            (() => {
                              sessionStorage.setItem('jarvis_token', ${JSONObject.quote(token)});
                              sessionStorage.setItem('jarvis_key', ${JSONObject.quote(sessionKey)});
                              location.replace('/');
                            })();
                        """.trimIndent()
                        v.evaluateJavascript(js, null)
                    } else if (url == baseUrl || url == "$baseUrl/") {
                        val js = """
                            (() => {
                              const b=document.getElementById('mic-btn'); if(b)b.style.display='none';
                              const n=document.querySelector('.logo'); if(n)n.innerHTML='<em>R</em>AFAEL';
                              const title=document.querySelector('title'); if(title)title.textContent='Rafael';
                            })();
                        """.trimIndent()
                        v.evaluateJavascript(js, null)
                    }
                }
            }
            loadUrl("$baseUrl/login")
        }
        val mic = Button(this).apply {
            text = "🎤  VOZ"
            setTextColor(Color.BLACK)
            setBackgroundColor(Color.rgb(0, 212, 255))
            setOnClickListener { toggleVoice() }
        }
        micButton = mic
        root.addView(status, LinearLayout.LayoutParams(-1, 30))
        root.addView(webView, LinearLayout.LayoutParams(-1, 0, 1f))
        root.addView(mic, LinearLayout.LayoutParams(-1, 58))
        setContentView(root)
    }

    private fun toggleVoice() {
        if (voiceSocket != null) stopVoice() else startVoice()
    }

    private fun startVoice() {
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.RECORD_AUDIO), 77)
            return
        }
        val minIn = AudioRecord.getMinBufferSize(16000, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val minOut = AudioTrack.getMinBufferSize(24000, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT)
        if (minIn <= 0 || minOut <= 0) { toast("Áudio não disponível"); return }
        val request = Request.Builder().url("${baseUrl.replace("http://", "ws://").replace("https://", "wss://")}/ws/phone-audio?token=$token").build()
        voiceSocket = http.newWebSocket(request, object : WebSocketListener() {
            override fun onOpen(ws: WebSocket, response: Response) {
                runOnUiThread { micButton?.text = "⏹  PARAR VOZ" }
                recorder = AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, 16000, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, minIn * 2)
                player = AudioTrack.Builder().setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build()).setAudioFormat(AudioFormat.Builder().setSampleRate(24000).setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build()).setBufferSizeInBytes(minOut * 2).setTransferMode(AudioTrack.MODE_STREAM).build()
                player?.play()
                recorder?.startRecording()
                recorderThread = thread(start = true, name = "rafael-phone-mic") {
                    val buf = ByteArray(2048)
                    while (voiceSocket != null) {
                        val n = recorder?.read(buf, 0, buf.size) ?: 0
                        if (n > 0) ws.send(ByteString.of(*buf.copyOf(n)))
                    }
                }
            }
            override fun onMessage(ws: WebSocket, bytes: ByteString) {
                player?.write(bytes.toByteArray(), 0, bytes.size)
            }
            override fun onFailure(ws: WebSocket, t: Throwable, response: Response?) {
                runOnUiThread { toast("Voz desconectada"); stopVoice() }
            }
            override fun onClosed(ws: WebSocket, code: Int, reason: String) {
                runOnUiThread { stopVoice() }
            }
        })
    }

    private fun stopVoice() {
        voiceSocket?.close(1000, "user")
        voiceSocket = null
        recorder?.runCatching { stop(); release() }
        recorder = null
        player?.runCatching { stop(); release() }
        player = null
        recorderThread = null
        runOnUiThread { micButton?.text = "🎤  VOZ" }
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == 42) {
            val result = if (resultCode == RESULT_OK && data?.data != null) arrayOf(data.data!!) else null
            uploadCallback?.onReceiveValue(result)
            uploadCallback = null
        }
    }

    override fun onDestroy() {
        stopVoice()
        webView?.destroy()
        super.onDestroy()
    }

    private fun toast(text: String) = Toast.makeText(this, text, Toast.LENGTH_SHORT).show()
}
