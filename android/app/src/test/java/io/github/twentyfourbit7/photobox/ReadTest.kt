package io.github.twentyfourbit7.photobox

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

// state.json is a reply the real listener made (tests/test_jukebox.py checks it still matches one), so these
// tests fail if the app stops reading what the PC sends.
class ReadTest {
    private val sample = javaClass.getResource("/state.json")!!.readText()

    @Test
    fun theStateFromTheBoxReadsInFull() {
        val s = Read.state(sample)
        assertEquals("Evie", s.me)
        assertFalse(s.admin)
        assertEquals(listOf("Dress Up", "Change the Face", "Cut Out"), s.rows.map { it.title })
        assertEquals(Look("Cat Eyes", "cat-eyes.svg"), s.rows[0].looks[0])
        assertEquals(listOf("Speech Bubble", "Mugshot", "Wanted"), s.rows[2].looks.map { it.name })
        assertEquals(17, s.rows.sumOf { it.looks.size })
        assertEquals(listOf(Person("Evie", null), Person("Max", null)), s.people)
        assertEquals("Dog", s.now!!.look)
        assertEquals("Max", s.now!!.name)
        assertFalse(s.now!!.mine)
        assertEquals(1, s.queue.size)
        assertTrue(s.queue[0].mine)
        assertEquals("Speech Bubble", s.queue[0].what)
        assertNull(s.rest)
    }

    @Test
    fun theTopPillCountsDownWhatIsOnAndTheQueueTabCountsWhatWaits() {
        val s = Read.state(sample)
        assertEquals(60, s.now!!.secs)
        assertEquals(60, s.queue[0].secs)
        assertEquals("Dog on now · 1:00", Words.chip(s))
        assertEquals("Dog on now · 0:42", Words.chip(s, gone = 18))
        assertEquals("Dog on now · 0:00", Words.chip(s, gone = 90))
        assertEquals("Nothing on", Words.chip(s.copy(now = null)))
        assertEquals("Back at half past four", Words.chip(s.copy(rest = "Back at half past four")))
        assertEquals("Queue (1)", Words.queueTab(s.queue.size))
        assertEquals("Queue", Words.queueTab(0))
        assertEquals("Pick On Evie on now · 0:05", Words.chip(s.copy(now = s.now!!.copy(look = null, person = "Evie", secs = 5))))
    }

    @Test
    fun aChoiceIsALookOrAPersonAndTheButtonAndHintSayWhich() {
        val s = Read.state(sample)
        val bubble = Choice("Speech Bubble", null)
        val evie = Choice(null, "Evie")
        assertEquals("Pick On Evie", evie.label)
        assertTrue(bubble.isIn(s))
        assertTrue(evie.isIn(s))
        assertFalse("not on this box", Choice(null, "Julie").isIn(s))
        assertFalse("a look the PC has dropped", Choice("Monocle", null).isIn(s))
        assertEquals("Just Evie, with a different look on each photo.", Words.hint(evie))
        assertEquals("Double tap a look to queue it straight away.", Words.hint(bubble))
        assertEquals("Double tap a look to queue it straight away.", Words.hint(null))
        assertEquals("Speech Bubble is queued.", Words.asked(bubble, s))
        val mine = s.copy(now = s.now!!.copy(look = "Speech Bubble", mine = true))
        assertEquals("Speech Bubble is on now.", Words.asked(bubble, mine))
    }

    @Test
    fun aRefusalSaysWhyInTheBoxsOwnWords() {
        assertEquals("No face for them yet.", Read.error("""{"error": "No face for them yet."}"""))
        assertNull(Read.error("<html>Bad gateway</html>"))
    }

    @Test
    fun onlyAPhotoBoxCodeIsTakenFromTheScanner() {
        assertEquals(Invite("https://mediaserver.example.ts.net/256bit7", "Ab3_-x9"),
            Read.invite("https://mediaserver.example.ts.net/256bit7#join=Ab3_-x9"))
        assertEquals(Invite("https://box.example/256bit7", "abc"), Read.invite(" https://box.example/256bit7/#join=abc\n"))
        assertNull("not https", Read.invite("http://box.example/256bit7#join=abc"))
        assertNull("no code", Read.invite("https://box.example/256bit7#join="))
        assertNull("a shop's QR", Read.invite("https://shop.example/offer"))
        assertNull("odd characters", Read.invite("https://box.example/256bit7#join=a b"))
        assertNull(Read.invite("https://#join=abc"))
        assertNull(Read.invite(null))
    }
}
