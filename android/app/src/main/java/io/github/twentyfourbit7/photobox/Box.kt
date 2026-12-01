package io.github.twentyfourbit7.photobox

import org.json.JSONArray
import org.json.JSONObject

// What the photo box's listener sends (listen.app_handler, jukebox.Jukebox.state). Read here, apart from the
// screens, so the unit tests can check it against a reply the real listener made (src/test/resources/state.json).

const val HEADER = "X-256bit7-Phone"

data class Look(val name: String, val icon: String)
data class Row(val title: String, val looks: List<Look>)
data class Person(val name: String, val face: Long?)
data class Turn(val id: String, val look: String?, val person: String?, val name: String, val mine: Boolean) {
    val what: String get() = look ?: person?.let { "Pick On $it" } ?: "a look"
}

data class State(
    val me: String,
    val admin: Boolean,
    val rows: List<Row>,
    val people: List<Person>,
    val now: Turn?,
    val queue: List<Turn>,
    val rest: String?,
)

/** Where a phone joins: the box's address and the one-time code, from the QR code Settings shows. */
data class Invite(val base: String, val code: String)

object Read {
    private fun <T> JSONArray?.each(f: (JSONObject) -> T): List<T> =
        if (this == null) emptyList() else (0 until length()).mapNotNull { optJSONObject(it)?.let(f) }

    private fun JSONObject.text(key: String): String? = if (isNull(key)) null else optString(key).ifEmpty { null }

    private fun turn(o: JSONObject) = Turn(
        id = o.opt("id").toString(),
        look = o.text("look"),
        person = o.text("person"),
        name = o.optString("name", "Someone"),
        mine = o.optBoolean("mine"),
    )

    /** A reply's state: the whole reply ({"state": ...}) or the state alone. */
    fun state(json: String): State {
        val top = JSONObject(json)
        val s = top.optJSONObject("state") ?: top
        val me = s.optJSONObject("me") ?: JSONObject()
        return State(
            me = me.optString("name"),
            admin = me.optBoolean("admin"),
            rows = s.optJSONArray("rows").each { r ->
                Row(r.optString("title"), r.optJSONArray("looks").each { Look(it.optString("name"), it.optString("icon")) })
            },
            people = s.optJSONArray("people").each { p ->
                Person(p.optString("name"), if (p.isNull("face")) null else p.optLong("face"))
            },
            now = s.optJSONObject("now")?.let(::turn),
            queue = s.optJSONArray("queue").each(::turn),
            rest = s.optJSONObject("rest")?.text("text"),
        )
    }

    /** What to show for a refusal: the listener's own words, or null if it didn't give any. */
    fun error(json: String): String? = try {
        JSONObject(json).optString("error").ifEmpty { null }
    } catch (e: Exception) {
        null
    }

    /** The QR code holds the address, then "#join=" and the code (phones.join_text). Anything else isn't ours. */
    fun invite(text: String?): Invite? {
        val t = text?.trim() ?: return null
        val at = t.indexOf("#join=")
        if (at < 0 || !t.startsWith("https://")) return null
        val base = t.substring(0, at).trimEnd('/')
        val code = t.substring(at + "#join=".length)
        if (base.length <= "https://".length || code.isEmpty() || !code.all { it.isLetterOrDigit() || it == '-' || it == '_' }) return null
        return Invite(base, code)
    }
}
