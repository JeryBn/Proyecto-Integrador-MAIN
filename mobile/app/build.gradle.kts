import java.net.URI
import groovy.json.JsonOutput

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

val deliveryStore = System.getenv("MAIN_SIGNING_STORE_FILE")
if (file("google-services.json").isFile) apply(plugin = "com.google.gms.google-services")
val deliveryStorePassword = System.getenv("MAIN_SIGNING_STORE_PASSWORD")
val deliveryAlias = System.getenv("MAIN_SIGNING_KEY_ALIAS")
val deliveryKeyPassword = System.getenv("MAIN_SIGNING_KEY_PASSWORD")
val deliveryReady = listOf(deliveryStore, deliveryStorePassword, deliveryAlias, deliveryKeyPassword).all { !it.isNullOrBlank() }
val deliveryOrigin = System.getenv("MAIN_PUBLIC_ORIGIN").orEmpty().trim().trimEnd('/')
val adminOrigin = System.getenv("MAIN_ADMIN_PUBLIC_ORIGIN").orEmpty().trim().trimEnd('/')
val campusName = System.getenv("MAIN_CAMPUS_NAME")?.trim()?.takeIf { it.isNotEmpty() } ?: "COLEGIA"
val campusColor = System.getenv("MAIN_CAMPUS_COLOR")?.takeIf { it.matches(Regex("#[0-9a-fA-F]{6}")) } ?: "#087f68"
fun isHttpsOrigin(value: String): Boolean {
    val uri = runCatching { URI(value) }.getOrNull() ?: return false
    return uri.scheme == "https" && uri.host != null && uri.rawUserInfo == null &&
        uri.rawQuery == null && uri.rawFragment == null && uri.rawPath.isEmpty() &&
        (uri.port == -1 || uri.port in 1..65535)
}
val deliveryOriginReady = isHttpsOrigin(deliveryOrigin)
val adminOriginReady = isHttpsOrigin(adminOrigin)

android {
    namespace = "pe.tecsup.main.mobile"
    compileSdk = 36
    defaultConfig {
        resValue("string", "app_name", campusName)
        applicationId = "pe.tecsup.main.mobile"
        minSdk = 26
        targetSdk = 36
        versionCode = 1
        versionName = "0.1.0"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        buildConfigField("String", "SERVER_ORIGIN", if (deliveryOriginReady) "\"$deliveryOrigin\"" else "\"\"")
        buildConfigField("String", "PORTAL_ORIGIN", JsonOutput.toJson(if (deliveryOriginReady) deliveryOrigin else ""))
        buildConfigField("String", "ADMIN_PORTAL_ORIGIN", JsonOutput.toJson(if (adminOriginReady) adminOrigin else ""))
        buildConfigField("String", "CAMPUS_NAME", JsonOutput.toJson(campusName))
        buildConfigField("String", "CAMPUS_COLOR", JsonOutput.toJson(campusColor))
    }
    buildFeatures { compose = true; buildConfig = true }
    signingConfigs {
        if (deliveryReady) create("delivery") {
            storeFile = file(deliveryStore!!)
            storePassword = deliveryStorePassword
            keyAlias = deliveryAlias
            keyPassword = deliveryKeyPassword
        }
    }
    buildTypes {
        getByName("debug") {
            buildConfigField("String", "SERVER_ORIGIN", JsonOutput.toJson("http://127.0.0.1:8088"))
            buildConfigField("String", "PORTAL_ORIGIN", JsonOutput.toJson("http://127.0.0.1:5173"))
            buildConfigField("String", "ADMIN_PORTAL_ORIGIN", JsonOutput.toJson("http://127.0.0.1:5174"))
        }
        getByName("release") { if(deliveryReady) signingConfig = signingConfigs.getByName("delivery") }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}

tasks.matching { it.name == "packageRelease" || it.name == "packageReleaseBundle" }.configureEach {
    doFirst {
        require(deliveryOriginReady) { "Configura MAIN_PUBLIC_ORIGIN con la URL HTTPS de MAIN, sin rutas ni credenciales." }
        require(adminOrigin.isEmpty() || adminOriginReady) {
            "Configura MAIN_ADMIN_PUBLIC_ORIGIN con el origen HTTPS del panel, sin rutas ni credenciales."
        }
        require(deliveryReady && file(deliveryStore!!).isFile) {
            "Configura las cuatro variables MAIN_SIGNING_* y el archivo de firma antes de generar una entrega."
        }
    }
}

dependencies {
    implementation("io.github.webrtc-sdk:android:150.7871.08")
    implementation("com.google.mlkit:genai-prompt:1.0.0-beta4")
    implementation("org.bouncycastle:bcprov-jdk18on:1.87")
    implementation("com.google.zxing:core:3.5.4")
    implementation(platform("com.google.firebase:firebase-bom:35.1.0"))
    implementation("com.google.firebase:firebase-messaging")
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.activity:activity-compose:1.13.0")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.10.0")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.10.0")
    implementation(platform("androidx.compose:compose-bom:2024.09.00"))
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")
    testImplementation("junit:junit:4.13.2")
    androidTestImplementation("androidx.test.ext:junit:1.3.0")
    androidTestImplementation("androidx.test:runner:1.7.0")
    androidTestImplementation("androidx.test.espresso:espresso-core:3.7.0")
    androidTestImplementation(platform("androidx.compose:compose-bom:2024.09.00"))
    androidTestImplementation("androidx.compose.ui:ui-test-junit4")
    debugImplementation("androidx.compose.ui:ui-test-manifest")
}
