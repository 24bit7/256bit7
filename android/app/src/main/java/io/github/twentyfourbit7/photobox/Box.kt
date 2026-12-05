package io.github.twentyfourbit7.photobox

import org.json.JSONArray
import org.json.JSONObject

// What the photo box's listener sends (listen.app_handler, jukebox.Jukebox.state). Read here, apart from the
// screens, so the unit tests can check it against a reply the real listener made (src/test/resources/state.json).

const val HEADER = "X-256bit7-Phone"

data class Look(val name: String, val icon: String)
data class Row(val title: String, val looks: List<Look>)
data class Person(val name: String, val face: Long?)
/** On now (secs: how long it has left) or waiting (secs: how long until it goes on). */
data class Turn(val id: String, val look: String?, val person: String?, val name: String, val mine: Boolean, val secs: Int) {
    val what: String get() = look ?: person?.let { "Pick On $it" } ?: "a look"
}

/** What a tap picks: a look, or a person for Pick On. */
data class Choice(val look: String?, val person: String?) {
    val label: String get() = look ?: "Pick On $person"
    fun isIn(s: State) = if (look != null) s.rows.any { r -> r.looks.any { it.name == look } } else s.people.any { it.name == person }
}

/** Who may take a request off the queue, on now or waiting: the admin's phone anyone's, every other phone its own
 *  (Ben, 5 Dec 2026). The box refuses the rest itself (jukebox.Jukebox.cancel), so this only says which cards swipe. */
fun canRemove(t: Turn, s: State) = s.admin || t.mine

/** What /app/cancel is sent. The box numbers its requests, and a number sent as text matches none of them. */
fun cancelBody(t: Turn): JSONObject = JSONObject().put("id", t.id.toLongOrNull() ?: t.id)

/** The words the screens use, here so the tests can read them. */
object Words {
    fun clock(secs: Int): String = secs.coerceAtLeast(0).let { "%d:%02d".format(it / 60, it % 60) }

    /** The pill at the top right. gone: seconds since the state came, so it counts down between looks at the box. */
    fun chip(s: State, gone: Int = 0): String {
        val now = s.now
        return when {
            s.rest != null -> s.rest
            now == null -> "Nothing on"
            else -> "${now.what} on now · ${clock(now.secs - gone)}"
        }
    }

    fun hint(c: Choice?) = if (c?.person != null) "Just ${c.person}, with a different look on each photo."
        else "Double tap a look to queue it straight away."

    fun queueTab(n: Int) = if (n > 0) "Queue ($n)" else "Queue"

    fun removed(t: Turn) = "${t.what} removed."

    /** Under the Queue tab's list, for a phone with something of its own there: nobody finds a swipe by themselves. */
    fun swipeHint(s: State): String? =
        if (!s.admin && (s.now?.mine == true || s.queue.any { it.mine })) "Swipe left to remove yours." else null

    fun asked(c: Choice, s: State): String {
        val now = s.now
        return if (now != null && now.mine && now.what == c.label) "${c.label} is on now." else "${c.label} is queued."
    }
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
        secs = o.optInt("left", o.optInt("in", 0)),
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
