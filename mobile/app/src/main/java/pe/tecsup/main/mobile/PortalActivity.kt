package pe.tecsup.main.mobile

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat

/** Hosts the same responsive portal served to browsers, with native tools one tap away. */
class PortalActivity : ComponentActivity() {
    private var webView: WebView? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val origin = Uri.parse(BuildConfig.PORTAL_ORIGIN)
        val adminOrigin = Uri.parse(BuildConfig.ADMIN_PORTAL_ORIGIN)
        val adminAvailable = adminOrigin.host != null
        val schoolUrl = origin.buildUpon().path("/").build().toString()
        val adminUrl = adminOrigin.buildUpon().path("/admin.html").build().toString()
        var showingAdmin = savedInstanceState?.getBoolean("showingAdmin") == true && adminAvailable
        fun startUrl() = if (showingAdmin) adminUrl else schoolUrl
        val nativeTools = Button(this).apply {
            text = "Herramientas de Android"
            isAllCaps = false
            setOnClickListener { startActivity(Intent(this@PortalActivity, MainActivity::class.java)) }
        }
        val browser = WebView(this).also { webView = it }
        val switchPortal = Button(this).apply {
            isAllCaps = false
            visibility = if (adminAvailable) View.VISIBLE else View.GONE
        }
        fun updatePortalControls() {
            switchPortal.text = if (showingAdmin) "Portal escolar" else "Administración"
            nativeTools.visibility = if (showingAdmin) View.GONE else View.VISIBLE
        }
        switchPortal.setOnClickListener {
            showingAdmin = !showingAdmin
            updatePortalControls()
            browser.loadUrl(startUrl())
        }
        updatePortalControls()
        val errorPanel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            visibility = View.GONE
            val padding = (24 * resources.displayMetrics.density).toInt()
            setPadding(padding, padding, padding, padding)
            addView(TextView(context).apply {
                text = "No se pudo abrir el portal de COLEGIA."
                gravity = Gravity.CENTER
                textSize = 18f
            })
            addView(Button(context).apply {
                text = "Reintentar"
                isAllCaps = false
                setOnClickListener {
                    if (origin.host != null) browser.loadUrl(startUrl())
                }
            })
        }
        setContentView(LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            ViewCompat.setOnApplyWindowInsetsListener(this) { view, insets ->
                val safe = insets.getInsets(WindowInsetsCompat.Type.systemBars() or
                    WindowInsetsCompat.Type.displayCutout() or WindowInsetsCompat.Type.ime())
                view.setPadding(safe.left, safe.top, safe.right, safe.bottom)
                insets
            }
            addView(browser, LinearLayout.LayoutParams(-1, 0, 1f))
            addView(errorPanel, LinearLayout.LayoutParams(-1, 0, 1f))
            addView(LinearLayout(context).apply {
                addView(nativeTools, LinearLayout.LayoutParams(0, -2, 1f))
                addView(switchPortal, LinearLayout.LayoutParams(0, -2, 1f))
            }, LinearLayout.LayoutParams(-1, -2))
        })
        fun showError() {
            browser.visibility = View.GONE
            errorPanel.visibility = View.VISIBLE
        }
        if (origin.host == null) {
            showError()
            return
        }
        browser.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            mixedContentMode = android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW
        }
        browser.webViewClient = object : WebViewClient() {
            private fun Uri.matchesOrigin(expected: Uri): Boolean =
                expected.host != null && userInfo == null && scheme == expected.scheme &&
                    host == expected.host && effectivePort() == expected.effectivePort()

            private fun Uri.effectivePort(): Int = if (port != -1) port else if (scheme == "https") 443 else 80

            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                val target = request.url
                return !target.matchesOrigin(origin) && !target.matchesOrigin(adminOrigin)
            }

            override fun onPageStarted(view: WebView, url: String, favicon: android.graphics.Bitmap?) {
                val page = Uri.parse(url)
                showingAdmin = page.matchesOrigin(adminOrigin) &&
                    (!page.matchesOrigin(origin) || page.path == "/admin.html" || page.path == "/moderation.html")
                updatePortalControls()
                view.tag = showingAdmin
                errorPanel.visibility = View.GONE
                view.visibility = View.VISIBLE
            }

            override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                if (request.isForMainFrame) showError()
            }

            override fun onReceivedHttpError(view: WebView, request: WebResourceRequest, response: WebResourceResponse) {
                if (request.isForMainFrame && response.statusCode >= 500) showError()
            }
        }
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (browser.canGoBack()) browser.goBack() else finish()
            }
        })
        if (savedInstanceState == null || browser.restoreState(savedInstanceState) == null) {
            browser.loadUrl(startUrl())
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        outState.putBoolean("showingAdmin", webView?.tag == true)
        webView?.saveState(outState)
        super.onSaveInstanceState(outState)
    }

    override fun onDestroy() {
        webView?.destroy()
        webView = null
        super.onDestroy()
    }
}
