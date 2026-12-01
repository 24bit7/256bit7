package io.github.twentyfourbit7.photobox

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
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

// The skeleton (stage four, 1 Dec 2026): set up with the QR code from 256bit7's Settings, then a plain list of
// the looks, where a tap asks for one. It proves the path end to end; the real screens come next.

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        val store = Store(this)
        setContent {
            MaterialTheme {
                Surface(Modifier.fillMaxSize()) {
                    PhotoBox(store, Modifier.safeDrawingPadding().padding(16.dp))
                }
            }
        }
    }
}

private const val AWAY = "Can't reach the photo box just now."

private sealed interface Screen {
    data class Setup(val note: String? = null) : Screen
    data object Loading : Screen
    data object Away : Screen
    data class Looks(val state: State) : Screen
}

@Composable
private fun PhotoBox(store: Store, modifier: Modifier) {
    var screen by remember { mutableStateOf<Screen>(if (store.key == null) Screen.Setup() else Screen.Loading) }
    var note by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()

    // What every call does with a failure: a removed phone goes back to setup, the rest say why
    suspend fun go(quiet: Boolean = false, call: suspend () -> State) {
        try {
            screen = Screen.Looks(call())
            if (!quiet || note == AWAY) note = null
        } catch (e: Refused) {
            if (e.code == 401) {
                store.forget()
                screen = Screen.Setup("This phone isn't set up with the photo box any more. Ask for a new code.")
            } else note = e.say
        } catch (e: CantReach) {
            if (screen is Screen.Looks) note = AWAY else screen = Screen.Away
        }
    }

    when (val s = screen) {
        is Screen.Setup -> Setup(s.note, modifier) { invite, name ->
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
        Screen.Loading -> Column(modifier.fillMaxSize(), Arrangement.Center, Alignment.CenterHorizontally) {
            CircularProgressIndicator()
            LaunchedEffect(Unit) { if (store.key != null) go { Net.state(store) } }
        }
        Screen.Away -> Column(modifier.fillMaxSize(), Arrangement.Center, Alignment.CenterHorizontally) {
            Text("Can't reach the photo box.", fontSize = 20.sp)
            Text("Its computer may be off, or this phone may have no internet.")
            Spacer(Modifier.height(16.dp))
            Button(onClick = { screen = Screen.Loading }) { Text("Try Again") }
        }
        is Screen.Looks -> {
            LaunchedEffect(Unit) {
                while (true) {  // what's on and the queue change by themselves: look again now and then
                    delay(5_000)
                    go(quiet = true) { Net.state(store) }
                }
            }
            Looks(s.state, note, store, modifier) { look ->
                scope.launch { go { Net.ask(store, look) }; if (note == null) note = "Asked for $look." }
            }
        }
    }
}

@Composable
private fun Setup(note: String?, modifier: Modifier, join: (Invite, String) -> Unit) {
    val context = LocalContext.current
    var name by remember { mutableStateOf("") }
    var said by remember(note) { mutableStateOf(note) }
    Column(modifier.fillMaxSize(), Arrangement.spacedBy(16.dp)) {
        Text("Photo Box", fontSize = 28.sp, fontWeight = FontWeight.Bold)
        Text("Ask a grown-up to open 256bit7's Settings and press Add a Phone. Then put your name in and scan the code.")
        OutlinedTextField(name, { name = it.take(20) }, label = { Text("Your name") }, singleLine = true,
            modifier = Modifier.fillMaxWidth())
        Button(enabled = name.isNotBlank(), onClick = {
            val options = GmsBarcodeScannerOptions.Builder().setBarcodeFormats(Barcode.FORMAT_QR_CODE).build()
            GmsBarcodeScanning.getClient(context, options).startScan()
                .addOnSuccessListener { code ->
                    val invite = Read.invite(code.rawValue)
                    if (invite == null) said = "That isn't a photo box code." else join(invite, name.trim())
                }
                .addOnFailureListener { said = "The camera couldn't read a code. Try again." }
        }) { Text("Scan Code") }
        said?.let { Text(it, color = MaterialTheme.colorScheme.error) }
    }
}

@Composable
private fun Looks(state: State, note: String?, store: Store, modifier: Modifier, ask: (String) -> Unit) {
    val context = LocalContext.current
    LazyColumn(modifier.fillMaxSize(), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        item { Text("Hi ${state.me}", fontSize = 24.sp, fontWeight = FontWeight.Bold) }
        item {
            val now = state.now
            Text(when {
                state.rest != null -> state.rest
                now == null -> "Nothing on. Pick a look!"
                now.mine -> "On now: your ${now.what}"
                else -> "On now: ${now.what} for ${now.name}"
            })
            if (state.queue.isNotEmpty()) Text("Waiting: ${state.queue.joinToString { if (it.mine) "you" else it.name }}")
            note?.let { Text(it, color = MaterialTheme.colorScheme.primary) }
        }
        for (row in state.rows) {
            item { Text(row.title, fontSize = 20.sp, fontWeight = FontWeight.Bold, modifier = Modifier.padding(top = 12.dp)) }
            items(row.looks, key = { row.title + it.name }) { look ->
                Row(Modifier.fillMaxWidth().clickable { ask(look.name) }.padding(vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    AsyncImage(
                        model = ImageRequest.Builder(context).data("${store.base}/app/icon/${look.icon}")
                            .addHeader(HEADER, store.key ?: "").decoderFactory(SvgDecoder.Factory()).build(),
                        contentDescription = null, modifier = Modifier.size(48.dp))
                    Spacer(Modifier.size(12.dp))
                    Text(look.name, fontSize = 18.sp)
                }
            }
        }
    }
}
