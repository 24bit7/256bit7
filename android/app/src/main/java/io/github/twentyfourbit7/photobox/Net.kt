package io.github.twentyfourbit7.photobox

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

/** The phone couldn't reach the box at all: the PC off, no internet, Funnel down. */
class CantReach : Exception()

/** The box answered no, in its own words. 401 means this phone isn't set up (or was removed). */
class Refused(val code: Int, val say: String) : Exception(say)

/** Where this phone's key is kept: the app's private storage, never backed up (allowBackup is off). */
class Store(context: Context) {
    private val prefs = context.getSharedPreferences("box", Context.MODE_PRIVATE)
    val base: String? get() = prefs.getString("base", null)
    val key: String? get() = prefs.getString("key", null)
    fun save(base: String, key: String) = prefs.edit().putString("base", base).putString("key", key).apply()
    fun forget() = prefs.edit().remove("key").apply()
}

object Net {
    /** A call to the box. Gives back the reply's text on a 200, else throws Refused or CantReach. */
    suspend fun call(base: String, key: String?, method: String, path: String, body: JSONObject? = null): String =
        withContext(Dispatchers.IO) {
            val c = try {
                URL(base + path).openConnection() as HttpURLConnection
            } catch (e: IOException) {
                throw CantReach()
            }
            try {
                c.requestMethod = method
                c.connectTimeout = 10_000
                c.readTimeout = 15_000
                if (key != null) c.setRequestProperty(HEADER, key)
                if (body != null) {
                    c.doOutput = true
                    c.setRequestProperty("Content-Type", "application/json")
                    c.outputStream.use { it.write(body.toString().toByteArray()) }
                }
                val code = c.responseCode
                val text = (if (code in 200..299) c.inputStream else c.errorStream)?.bufferedReader()?.use { it.readText() } ?: ""
                if (code != 200) throw Refused(code, Read.error(text) ?: "The photo box said no ($code).")
                text
            } catch (e: IOException) {
                throw CantReach()
            } finally {
                c.disconnect()
            }
        }

    /** Join with a code from the QR: the reply's key is kept, and the state comes with it. */
    suspend fun join(store: Store, invite: Invite, name: String): State {
        val text = call(invite.base, null, "POST", "/app/join", JSONObject().put("code", invite.code).put("name", name))
        val key = JSONObject(text).getString("phone")
        store.save(invite.base, key)
        return Read.state(text)
    }

    suspend fun state(store: Store): State = Read.state(call(store.base!!, store.key, "GET", "/app/state"))

    suspend fun cancel(store: Store, t: Turn): State = Read.state(call(store.base!!, store.key, "POST", "/app/cancel", cancelBody(t)))

    suspend fun ask(store: Store, c: Choice): State = Read.state(call(store.base!!, store.key, "POST", "/app/ask",
        if (c.person != null) JSONObject().put("person", c.person) else JSONObject().put("look", c.look)))
}
