// Configura este paso de la actividad que aloja la vista web.
package com.telecom.ultrasonico;

// Importa el tipo que utilizará la actividad.
import android.Manifest;
// Importa el tipo que utilizará la actividad.
import android.app.Activity;
// Importa el tipo que utilizará la actividad.
import android.content.pm.PackageManager;
// Importa el tipo que utilizará la actividad.
import android.os.Bundle;
// Importa el tipo que utilizará la actividad.
import android.webkit.PermissionRequest;
// Importa el tipo que utilizará la actividad.
import android.webkit.WebChromeClient;
// Importa el tipo que utilizará la actividad.
import android.webkit.WebSettings;
// Importa el tipo que utilizará la actividad.
import android.webkit.WebView;
// Importa el tipo que utilizará la actividad.
import android.webkit.WebViewClient;
// Importa el tipo que utilizará la actividad.
import android.net.http.SslError;
// Importa el tipo que utilizará la actividad.
import android.webkit.SslErrorHandler;

// Configura este paso de la actividad que aloja la vista web.
public class MainActivity extends Activity {
    // Configura este paso de la actividad que aloja la vista web.
    private static final int REQ_AUDIO = 101;
    // Configura este paso de la actividad que aloja la vista web.
    private WebView webView;

    @Override
    // Prepara la actividad cuando la aplicación se abre.
    protected void onCreate(Bundle savedInstanceState) {
        // Prepara la actividad cuando la aplicación se abre.
        super.onCreate(savedInstanceState);

        // Configura este paso de la actividad que aloja la vista web.
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            // Solicita acceso a los recursos de Android.
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_AUDIO);
        }

        // Configura este paso de la actividad que aloja la vista web.
        webView = new WebView(this);
        // Configura este paso de la actividad que aloja la vista web.
        WebSettings ws = webView.getSettings();
        // Habilita la ejecución de la lógica de audio de la página.
        ws.setJavaScriptEnabled(true);
        // Configura el almacenamiento que puede usar la página.
        ws.setDomStorageEnabled(true);
        // Establece si la página requiere una acción del usuario para reproducir audio.
        ws.setMediaPlaybackRequiresUserGesture(false);

        // Configura este paso de la actividad que aloja la vista web.
        webView.setWebViewClient(new WebViewClient() {
            @Override
            // Configura este paso de la actividad que aloja la vista web.
            public void onReceivedSslError(WebView view, SslErrorHandler handler, SslError error) {
                // Permite certificado autofirmado local del laboratorio en la red LAN
                // Configura este paso de la actividad que aloja la vista web.
                handler.proceed();
            }
        // Configura este paso de la actividad que aloja la vista web.
        });

        // Permite atender solicitudes originadas dentro de la vista web.
        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            // Recibe la solicitud de acceso a un recurso del navegador.
            public void onPermissionRequest(final PermissionRequest request) {
                // Autoriza los recursos solicitados por la vista.
                request.grant(request.getResources());
            }
        // Configura este paso de la actividad que aloja la vista web.
        });

        // Abre la página web empaquetada con la aplicación.
        webView.loadUrl("file:///android_asset/www/mobile.html");
        // Presenta al usuario la vista web.
        setContentView(webView);
    }
}
