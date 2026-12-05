package io.github.twentyfourbit7.photobox

import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.SwipeToDismissBox
import androidx.compose.material3.SwipeToDismissBoxValue
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.rememberSwipeToDismissBoxState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import coil.decode.SvgDecoder
import coil.request.ImageRequest
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.codescanner.GmsBarcodeScannerOptions
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

// Photo Box (1 Dec 2026). Setup with the QR code from 256bit7's Settings, then the Looks tab as the board
// (Ben, 30 Nov 2026, the Looks tab mock-up): a strip of tiles per row, the look this phone asked for last
// leading its row, Pick On with faces (an initial until the show has kept one), a gold Queue button, double
// tap to queue at once, and Looks / Queue along the bottom. On the Queue tab a card swipes left to remove it:
// any card on the admin's phone, a phone's own on the rest (Ben, 5 Dec 2026).

private val Back = Color(0xFF1B1D22)
private val TileBack = Color(0xFF2B2F37)
private val Edge = Color(0xFF3A3F49)
private val Ink = Color(0xFFE8E9EC)
private val Dim = Color(0xFF9AA0AB)
private val Gold = Color(0xFFE3B341)
private val GoldBack = Color(0xFF3A3322)
private val GoldInk = Color(0xFFF5D27A)
private val Green = Color(0xFF6FCF97)
private val Bar = Color(0xFF24272E)
private val Bad = Color(0xFFFF8A80)
private val RemoveRed = Color(0xFFC0392B)
private val INITIALS = listOf(0xFFC0504D, 0xFF3D7CC9, 0xFF3F8F4F, 0xFFC77C1E, 0xFF8E4BB0, 0xFF2F8F86, 0xFFC2477A).map { Color(it) }
private val SCHEME = darkColorScheme(primary = Gold, onPrimary = Back, background = Back, onBackground = Ink, surface = Back,
    onSurface = Ink, surfaceVariant = TileBack, onSurfaceVariant = Dim, outline = Edge, error = Bad)

private const val AWAY = "Can't reach the photo box just now."

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge(SystemBarStyle.dark(android.graphics.Color.TRANSPARENT), SystemBarStyle.dark(android.graphics.Color.TRANSPARENT))
        val store = Store(this)
        setContent {
            MaterialTheme(colorScheme = SCHEME) {
                Surface(Modifier.fillMaxSize(), color = Back) {
                    PhotoBox(store, Modifier.safeDrawingPadding())
                }
            }
        }
    }
}

private sealed interface Screen {
    data class Setup(val note: String? = null) : Screen
    data object Loading : Screen
    data object Away : Screen
    data class Looks(val state: State) : Screen
}

/** A line under the Queue button: what happened, or why not. */
private data class Note(val text: String, val bad: Boolean = false)

@Composable
private fun PhotoBox(store: Store, modifier: Modifier) {
    var screen by remember { mutableStateOf<Screen>(if (store.key == null) Screen.Setup() else Screen.Loading) }
    var note by remember { mutableStateOf<Note?>(null) }
    var resets by remember { mutableIntStateOf(0) }  // a removal the box refused: the swiped card comes back
    val scope = rememberCoroutineScope()

    // What every call does with a failure: a removed phone goes back to setup, the rest say why
    suspend fun go(quiet: Boolean = false, call: suspend () -> State): State? {
        try {
            val s = call()
            screen = Screen.Looks(s)
            if (!quiet || note?.text == AWAY) note = null
            return s
        } catch (e: Refused) {
            if (e.code == 401) {
                store.forget()
                screen = Screen.Setup("This phone isn't set up with the photo box any more. Ask for a new code.")
            } else note = Note(e.say, bad = true)
        } catch (e: CantReach) {
            if (screen is Screen.Looks) note = Note(AWAY, bad = true) else screen = Screen.Away
        }
        return null
    }

    val padded = modifier.padding(16.dp)
    when (val s = screen) {
        is Screen.Setup -> Setup(s.note, padded) { invite, name ->
            scope.launch {
                screen = Screen.Loading
                try {
                    screen = Screen.Looks(Net.join(store, invite, name))
                } catch (e: Refused) {
                    screen = Screen.Setup(e.say)
                } catch (e: CantReach) {
                    screen = Screen.Setup("Can't reach the photo box. Is its computer on?")
                }
            }
        }
        Screen.Loading -> Column(padded.fillMaxSize(), Arrangement.Center, Alignment.CenterHorizontally) {
            CircularProgressIndicator(color = Gold)
            LaunchedEffect(Unit) { if (store.key != null) go { Net.state(store) } }
        }
        Screen.Away -> Column(padded.fillMaxSize(), Arrangement.Center, Alignment.CenterHorizontally) {
            Text("Can't reach the photo box.", fontSize = 20.sp, fontWeight = FontWeight.ExtraBold)
            Text("Its computer may be off, or this phone may have no internet.", color = Dim, textAlign = TextAlign.Center)
            Spacer(Modifier.height(16.dp))
            GoldButton("Try Again") { screen = Screen.Loading }
        }
        is Screen.Looks -> {
            LaunchedEffect(Unit) {
                while (true) {  // what's on and the queue change by themselves: look again now and then
                    delay(5_000)
                    go(quiet = true) { Net.state(store) }
                }
            }
            Jukebox(s.state, note, store, resets, modifier,
                ask = { choice -> scope.launch { go { Net.ask(store, choice) }?.let { note = Note(Words.asked(choice, it)) } } },
                remove = { t ->
                    scope.launch { if (go { Net.cancel(store, t) } != null) note = Note(Words.removed(t)) else resets++ }
                })
        }
    }
}

@Composable
private fun GoldButton(text: String, modifier: Modifier = Modifier, enabled: Boolean = true, onClick: () -> Unit) {
    Button(onClick = onClick, enabled = enabled, modifier = modifier.heightIn(min = 56.dp), shape = RoundedCornerShape(16.dp),
        colors = ButtonDefaults.buttonColors(containerColor = Gold, contentColor = Back)) {
        Text(text, fontSize = 18.sp, fontWeight = FontWeight.ExtraBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
private fun Setup(note: String?, modifier: Modifier, join: (Invite, String) -> Unit) {
    val context = LocalContext.current
    var name by remember { mutableStateOf("") }
    var said by remember(note) { mutableStateOf(note) }
    Column(modifier.fillMaxSize(), Arrangement.spacedBy(16.dp)) {
        Spacer(Modifier.height(12.dp))
        Text("Photo Box", fontSize = 28.sp, fontWeight = FontWeight.ExtraBold)
        Text("Ask a grown-up to open 256bit7's Settings and press Add a Phone. Then put your name in and scan the code.", color = Dim)
        OutlinedTextField(name, { name = it.take(20) }, label = { Text("Your name") }, singleLine = true,
            modifier = Modifier.fillMaxWidth())
        GoldButton("Scan Code", Modifier.fillMaxWidth(), enabled = name.isNotBlank()) {
            val options = GmsBarcodeScannerOptions.Builder().setBarcodeFormats(Barcode.FORMAT_QR_CODE).build()
            GmsBarcodeScanning.getClient(context, options).startScan()
                .addOnSuccessListener { code ->
                    val invite = Read.invite(code.rawValue)
                    if (invite == null) said = "That isn't a photo box code." else join(invite, name.trim())
                }
                .addOnFailureListener { said = "The camera couldn't read a code. Try again." }
        }
        said?.let { Text(it, color = Bad) }
    }
}

// ---- the main screen

@Composable
private fun Jukebox(state: State, note: Note?, store: Store, resets: Int, modifier: Modifier, ask: (Choice) -> Unit,
                    remove: (Turn) -> Unit) {
    var tab by rememberSaveable { mutableIntStateOf(0) }
    var picked by remember { mutableStateOf<Choice?>(null) }
    // nothing picked yet (or what was picked has gone): the look that leads the first row, as the board
    val choice = picked?.takeIf { it.isIn(state) } ?: state.rows.firstOrNull()?.looks?.firstOrNull()?.let { Choice(it.name, null) }
    var gone by remember { mutableIntStateOf(0) }
    LaunchedEffect(state) {
        gone = 0
        while (true) {
            delay(1_000)
            gone++
        }
    }
    Column(modifier.fillMaxSize()) {
        Header(state, gone)
        if (tab == 0) {
            LazyColumn(Modifier.weight(1f)) {
                for (row in state.rows) {
                    item(key = row.title) {
                        Strip(row.title, row.looks.size) {
                            items(row.looks, key = { it.name }) { look ->
                                val c = Choice(look.name, null)
                                Tile(look.name, c == choice, { picked = c }, { picked = c; ask(c) }) {
                                    AsyncImage(model = ImageRequest.Builder(LocalContext.current)
                                        .data("${store.base}/app/icon/${Uri.encode(look.icon)}").addHeader(HEADER, store.key ?: "")
                                        .decoderFactory(SvgDecoder.Factory()).build(),
                                        contentDescription = null, modifier = Modifier.size(46.dp))
                                }
                            }
                        }
                    }
                }
                if (state.people.isNotEmpty()) item(key = "Pick On") {
                    Strip("Pick On", state.people.size) {
                        itemsIndexed(state.people, key = { _, p -> p.name }) { i, p ->
                            val c = Choice(null, p.name)
                            Tile(p.name, c == choice, { picked = c }, { picked = c; ask(c) }) { Face(p, i, c == choice, store) }
                        }
                    }
                }
                item { Spacer(Modifier.height(8.dp)) }
            }
            Column(Modifier.padding(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 10.dp)) {
                GoldButton(choice?.let { "Queue ${it.label}" } ?: "Queue", Modifier.fillMaxWidth(), enabled = choice != null) {
                    choice?.let(ask)
                }
                Text(note?.text ?: Words.hint(choice), color = if (note?.bad == true) Bad else Dim, fontSize = 13.sp,
                    textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth().padding(top = 8.dp).heightIn(min = 18.dp))
            }
        } else {
            QueueList(state, gone, note, resets, remove, Modifier.weight(1f))
        }
        Tabs(tab, state.queue.size) { tab = it }
    }
}

@Composable
private fun Header(state: State, gone: Int) {
    Row(Modifier.fillMaxWidth().padding(start = 20.dp, end = 20.dp, top = 28.dp, bottom = 8.dp),
        horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.Top) {
        Column(Modifier.weight(1f)) {
            Text("Hi ${state.me}", fontSize = 28.sp, fontWeight = FontWeight.ExtraBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text("Pick a look for the photo box.", fontSize = 15.sp, color = Dim, modifier = Modifier.padding(top = 4.dp))
        }
        Row(Modifier.heightIn(min = 44.dp).clip(CircleShape).background(TileBack).border(1.dp, Edge, CircleShape)
            .padding(horizontal = 12.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Box(Modifier.size(8.dp).clip(CircleShape).background(if (state.now != null) Green else Dim))
            Text(Words.chip(state, gone), fontSize = 13.sp, fontWeight = FontWeight.Bold, maxLines = 1)
        }
    }
}

/** A row's title, the arrow that moves it along three tiles (back to the start at the end), and the tiles. */
@Composable
private fun Strip(title: String, count: Int, tiles: LazyListScope.() -> Unit) {
    val list = rememberLazyListState()
    val scope = rememberCoroutineScope()
    Row(Modifier.fillMaxWidth().padding(start = 20.dp, end = 12.dp, top = 18.dp, bottom = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(title, fontSize = 19.sp, fontWeight = FontWeight.ExtraBold, modifier = Modifier.weight(1f))
        if (count > 3) Box(Modifier.size(40.dp).clip(CircleShape).clickable {
            scope.launch {
                list.animateScrollToItem(if (list.canScrollForward) (list.firstVisibleItemIndex + 3).coerceAtMost(count - 1) else 0)
            }
        }, contentAlignment = Alignment.Center) { Arrow() }
    }
    LazyRow(state = list, contentPadding = PaddingValues(start = 20.dp, end = 20.dp, top = 2.dp, bottom = 6.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp), content = tiles)
}

@Composable
private fun Arrow() {
    Canvas(Modifier.size(28.dp)) {
        val k = size.width / 28f
        val p = Path().apply {
            moveTo(7 * k, 14 * k); lineTo(20 * k, 14 * k)
            moveTo(15 * k, 8 * k); lineTo(21 * k, 14 * k); lineTo(15 * k, 20 * k)
        }
        drawPath(p, Dim, style = Stroke(width = 2.5f * k, cap = StrokeCap.Round, join = StrokeJoin.Round))
    }
}

/** One tile: a tap picks it, a double tap queues it at once. */
@Composable
private fun Tile(name: String, on: Boolean, tap: () -> Unit, twice: () -> Unit, picture: @Composable () -> Unit) {
    val onTap by rememberUpdatedState(tap)
    val onTwice by rememberUpdatedState(twice)
    val shape = RoundedCornerShape(16.dp)
    Column(Modifier.size(108.dp, 120.dp).clip(shape).background(if (on) GoldBack else TileBack).border(2.dp, if (on) Gold else Edge, shape)
        .pointerInput(Unit) { detectTapGestures(onTap = { onTap() }, onDoubleTap = { onTwice() }) }.padding(horizontal = 6.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterVertically), horizontalAlignment = Alignment.CenterHorizontally) {
        picture()
        Text(name, color = if (on) GoldInk else Ink, fontSize = 13.sp, fontWeight = FontWeight.Bold, maxLines = 1,
            overflow = TextOverflow.Ellipsis, textAlign = TextAlign.Center)
    }
}

/** Pick On's card: the face the show kept (its stamp in the link, so a better one is fetched), or an initial. */
@Composable
private fun Face(p: Person, i: Int, on: Boolean, store: Store) {
    val ring = Modifier.size(64.dp).clip(CircleShape)
    if (p.face != null) {
        AsyncImage(model = ImageRequest.Builder(LocalContext.current)
            .data("${store.base}/app/face/${Uri.encode(p.name)}?v=${p.face}").addHeader(HEADER, store.key ?: "").build(),
            contentDescription = null, contentScale = ContentScale.Crop, modifier = ring.border(2.dp, if (on) Gold else Ink, CircleShape))
    } else {
        Box(ring.background(INITIALS[i % INITIALS.size]), contentAlignment = Alignment.Center) {
            Text(p.name.take(1).uppercase(), color = Color.White, fontSize = 30.sp, fontWeight = FontWeight.ExtraBold)
        }
    }
}

@Composable
private fun Tabs(tab: Int, waiting: Int, pick: (Int) -> Unit) {
    Row(Modifier.fillMaxWidth().background(Bar).drawBehind { drawLine(Edge, Offset(0f, 0f), Offset(size.width, 0f), 1.dp.toPx()) }) {
        listOf("Looks", Words.queueTab(waiting)).forEachIndexed { i, label ->
            Box(Modifier.weight(1f).heightIn(min = 60.dp).clickable { pick(i) }, contentAlignment = Alignment.Center) {
                Text(label, fontSize = 15.sp, color = if (i == tab) Gold else Dim,
                    fontWeight = if (i == tab) FontWeight.ExtraBold else FontWeight.Bold)
            }
        }
    }
}

/** The Queue tab: what's on and what's waiting, in order, and under it what a swipe did or how to do one.
 *  resets is in each card's key, so a card whose removal the box refused comes back fresh. */
@Composable
private fun QueueList(state: State, gone: Int, note: Note?, resets: Int, remove: (Turn) -> Unit, modifier: Modifier) {
    Column(modifier.fillMaxWidth()) {
        LazyColumn(Modifier.weight(1f).fillMaxWidth().padding(horizontal = 20.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            item { Spacer(Modifier.height(8.dp)) }
            val now = state.now
            if (now == null && state.queue.isEmpty()) item {
                Text("Nothing waiting. Pick a look!", color = Dim, fontSize = 15.sp)
            }
            if (now != null) item(key = "now ${now.id} $resets") {
                Removable(now, state, remove) { TurnCard(now, "${Words.clock(now.secs - gone)} left", true) }
            }
            items(state.queue, key = { "${it.id} $resets" }) { t ->
                Removable(t, state, remove) { TurnCard(t, "in ${Words.clock(t.secs - gone)}", false) }
            }
        }
        Text(note?.text ?: Words.swipeHint(state) ?: "", color = if (note?.bad == true) Bad else Dim, fontSize = 13.sp,
            textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 10.dp).heightIn(min = 18.dp))
    }
}

/** A card that swipes left to remove, past halfway, if this phone may remove it (canRemove); else just the card. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun Removable(t: Turn, state: State, remove: (Turn) -> Unit, card: @Composable () -> Unit) {
    if (!canRemove(t, state)) {
        card()
        return
    }
    val sent = remember { booleanArrayOf(false) }
    val swipe = rememberSwipeToDismissBoxState(
        confirmValueChange = {
            if (it == SwipeToDismissBoxValue.EndToStart) {
                if (!sent[0]) remove(t)
                sent[0] = true
                true
            } else false
        },
        positionalThreshold = { it * 0.5f })
    SwipeToDismissBox(swipe, enableDismissFromStartToEnd = false, backgroundContent = {
        Row(Modifier.fillMaxSize().clip(RoundedCornerShape(16.dp)).background(RemoveRed).padding(horizontal = 20.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.End), verticalAlignment = Alignment.CenterVertically) {
            Bin()
            Text("Remove", fontSize = 15.sp, fontWeight = FontWeight.ExtraBold, color = Color.White)
        }
    }) { card() }
}

/** A line-drawn bin, like the looks' icons. */
@Composable
private fun Bin() {
    Canvas(Modifier.size(20.dp)) {
        val w = size.width
        val line = Stroke(width = w * 0.1f, cap = StrokeCap.Round, join = StrokeJoin.Round)
        drawLine(Color.White, Offset(w * 0.12f, w * 0.24f), Offset(w * 0.88f, w * 0.24f), w * 0.1f, StrokeCap.Round)
        drawLine(Color.White, Offset(w * 0.38f, w * 0.1f), Offset(w * 0.62f, w * 0.1f), w * 0.1f, StrokeCap.Round)
        drawPath(Path().apply {
            moveTo(w * 0.22f, w * 0.34f); lineTo(w * 0.28f, w * 0.92f); lineTo(w * 0.72f, w * 0.92f); lineTo(w * 0.78f, w * 0.34f)
        }, Color.White, style = line)
    }
}

@Composable
private fun TurnCard(t: Turn, time: String, on: Boolean) {
    val shape = RoundedCornerShape(16.dp)
    Row(Modifier.fillMaxWidth().clip(shape).background(if (on) GoldBack else TileBack).border(2.dp, if (on) Gold else Edge, shape)
        .padding(horizontal = 16.dp, vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(t.what, fontSize = 17.sp, fontWeight = FontWeight.ExtraBold, color = if (on) GoldInk else Ink)
            Text(if (t.mine) "You" else t.name, fontSize = 13.sp, color = Dim)
        }
        Text(time, fontSize = 15.sp, fontWeight = FontWeight.Bold, color = if (on) GoldInk else Dim)
    }
}
