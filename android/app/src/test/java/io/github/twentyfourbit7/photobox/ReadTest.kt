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
        assertEquals(Look("Speech Bubble", "speech-bubble.svg"), s.rows[0].looks[0])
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
