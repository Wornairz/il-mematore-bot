"""Telegram interface text. The agent follows the language of the conversation."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Messages:
    commands: dict[str, str]
    hello: str
    examples_button: str
    help_button: str
    use_button: str
    random_button: str
    another_button: str
    invent_button: str
    invent_context: str
    no_template: str
    more_button: str
    page_context: str
    edit_button: str
    change_button: str
    variant_button: str
    download_button: str
    variant_context: str
    edit_prompt: str
    change_prompt: str
    edit_context: str
    change_context: str
    selected: str
    selection_context: str
    expired: str
    busy: str
    help: str
    examples: str
    reset: str
    limits: str
    privacy: str
    feedback: str
    feedback_button: str
    low_quota: str
    unknown_command: str
    private: str
    got_photo: str
    got_album: str
    photos_full: str
    no_photos: str
    photo_label: str
    gallery: str
    forget_button: str
    forgotten: str
    old_gallery: str
    unsupported: str
    bad_picture: str
    too_big: str
    limit_reached: str
    failed: str
    working: str
    searching: str
    rendering: str


EN = Messages(
    commands={
        "start": "Meet Il Mematore",
        "help": "Learn how to make a meme",
        "examples": "Get ideas for your next meme",
        "random": "Discover a random template",
        "photos": "View or forget your photos",
        "reset": "Forget this conversation and its photos",
        "limits": "Check today's remaining requests",
        "privacy": "How the bot handles messages and photos",
        "feedback": "Report a problem or suggest an idea",
    },
    hello=(
        "👋 Hi, I'm Il Mematore! Tell me what you have in mind.\n\n"
        "🔍 “What's the meme with the dog in a burning room?”\n"
        "✍️ “Make a Drake meme. No to studying, yes to Minecraft.”\n"
        "📸 Send a photo and tell me where to put it.\n\n"
        "Try /examples for ideas or /help for a quick guide."
    ),
    examples_button="💡 Examples",
    help_button="❓ Help",
    use_button="Use this template",
    random_button="🎲 Surprise me",
    another_button="🎲 Another one",
    invent_button="💡 Make one for me · 1 request",
    invent_context="Make a meme now with template {slug}. Invent a short joke and use only the template.",
    no_template="No matches this time. Try /random again or describe a meme.",
    more_button="🔄 Show more",
    page_context="The templates now on screen, in order: {slugs}.",
    edit_button="✏️ Edit text",
    change_button="🖼 Change template",
    variant_button="🔄 Make a variation · 1 request",
    download_button="📎 Download original",
    variant_context="Make a new version of this meme with a different joke on the same topic. "
                    "Keep the template and photos. Render it now. Original meme: {recipe}",
    edit_prompt="What should I change? Send the new text or tell me which line to rewrite.",
    change_prompt="Which template should I use instead? Name it, describe it or say “you pick”.",
    edit_context="Edit the text on this meme, keeping the template and photos: {recipe}",
    change_context="Recreate this meme on a different template, keeping the text and photos: {recipe}",
    selected="You picked {name}. What should I write on it? You can also ask me to come up with the joke.",
    selection_context="Selected template: {slug}. Use it unless I ask for something else.",
    expired="This button has expired. Ask me to show the meme again.",
    busy="I'm still working on your last request. Try again in a moment.",
    help=(
        "🔍 Describe a scene, name a meme or tell me what happened. "
        "Tap a number or say “use the second one”.\n\n"
        "✍️ Give me the exact words or let me write the joke. "
        "Use the buttons to edit the text or switch templates. "
        "Making a variation writes a new joke and uses one request.\n\n"
        "📸 Send a photo or an album. Add instructions now or later. Use /photos to review or forget them.\n\n"
        "I remember up to {turns} recent exchanges and {photos} photos until I restart.\n\n"
        "/random — Surprise me\n/examples — Requests to try\n/limits — Daily allowance\n/reset — Start fresh\n"
        "/privacy — How your data is used\n/feedback — Report a problem or suggest an idea"
    ),
    feedback="💬 Have an idea or found a bug? Open the link below and describe what you expected and what happened. "
             "Your report may be public. Leave out personal data, photos and keys. I won't forward this chat.",
    feedback_button="Send feedback",
    privacy=(
        "🔒 Your data in Il Mematore\n\n"
        "Telegram delivers your messages and photos. I use your Telegram ID and username to check access "
        "and your ID to count daily requests.\n\n"
        "When you send a request, the language model receives your text, recent context and photo previews. "
        "The meme server receives search terms, text and photos used to create the meme.\n\n"
        "I keep up to {turns} exchanges, {photos} uploaded photos and {turns} interactive results "
        "including downloadable files in memory until they are replaced, cleared or the bot restarts.\n\n"
        "Use /photos to forget uploads and related files or /reset to clear the conversation. "
        "Neither action resets your daily count or deletes Telegram messages or data already sent to other services."
    ),
    examples=(
        "💡 Try one of these messages\n\n"
        "“Find the meme with a guy sweating over two red buttons.”\n\n"
        "“Make a meme about a meeting that could have been an email. You pick the template.”\n\n"
        "“On Drake, put ‘go to bed early’ at the top and ‘one more episode’ at the bottom.”\n\n"
        "Afterwards, try “keep the picture but change the last line to ‘one more season’”."
    ),
    reset="🧹 I've forgotten this conversation and its photos. Your Telegram messages and daily allowance are unchanged.",
    limits="📊 Requests left today: {remaining} of {limit}.\nResets at midnight server time (UTC{offset}).",
    low_quota="Requests left today: {remaining}. See /limits for details.",
    unknown_command="I don't know that command. Try /help or tell me what meme you want.",
    private="This bot is private. Your Telegram ID is {user_id}.",
    got_photo="Got it! What should I do with this photo? See /photos to review your pictures.",
    got_album="I received {count} photos. What should I do with them? See /photos for their numbers.",
    photos_full="Only the last {limit} photos are available. See /photos.",
    no_photos="I have no photos for this chat. Send a photo or an album to get started.",
    photo_label="Photo {number}",
    gallery="📸 Photos available: {count} of {limit}. Try “use photo {number}”. Forgetting photos also clears "
            "downloads of memes made with them. Your Telegram chat stays intact.",
    forget_button="Forget all photos",
    forgotten="I've forgotten your photos and the memes made with them. Your text history is still here.",
    old_gallery="This gallery is out of date. Open /photos again.",
    unsupported="I can only read text and photos.",
    bad_picture="I can't read that picture. Try sending it as a photo.",
    too_big="That picture is bigger than 20 MB.",
    limit_reached="You reached today's limit. Check /limits to see when it resets.",
    failed="Sorry, something went wrong. Try again in a moment.",
    working="💭 Thinking about your request…",
    searching="🔍 Looking for the right template…",
    rendering="🎨 Preparing your meme…",
)

IT = Messages(
    commands={
        "start": "Scopri Il Mematore",
        "help": "Come si crea un meme",
        "examples": "Trova ispirazione per il tuo prossimo meme",
        "random": "Scopri un template a caso",
        "photos": "Rivedi o dimentica le tue foto",
        "reset": "Dimentica la conversazione e le foto",
        "limits": "Controlla quante richieste ti restano oggi",
        "privacy": "Come il bot usa messaggi e foto",
        "feedback": "Segnala un problema o suggerisci un’idea",
    },
    hello=(
        "👋 Ciao, sono Il Mematore! Dimmi che meme hai in mente.\n\n"
        "🔍 «Come si chiama quello del cane nella stanza in fiamme?»\n"
        "✍️ «Fammi un Drake con no a studiare e sì a Minecraft.»\n"
        "📸 Mandami una foto e dimmi dove inserirla.\n\n"
        "Prova /examples per qualche idea o /help per una guida rapida."
    ),
    examples_button="💡 Esempi",
    help_button="❓ Guida",
    use_button="Usa questo template",
    random_button="🎲 Sorprendimi",
    another_button="🎲 Un altro",
    invent_button="💡 Inventati qualcosa · 1 richiesta",
    invent_context="Crea subito un meme con il template {slug}. Inventa una battuta breve e usa solo il template.",
    no_template="Questa volta non ho trovato niente. Riprova con /random o descrivimi un meme.",
    more_button="🔄 Mostramene altri",
    page_context="I template ora visibili, in ordine: {slugs}.",
    edit_button="✏️ Modifica testo",
    change_button="🖼 Cambia template",
    variant_button="🔄 Crea variante · 1 richiesta",
    download_button="📎 Scarica originale",
    variant_context="Crea una variante di questo meme con una battuta diversa sullo stesso tema. "
                    "Mantieni il template e le foto. Generala subito. Meme originale: {recipe}",
    edit_prompt="Cosa vuoi cambiare? Mandami il nuovo testo o dimmi quale frase riscrivere.",
    change_prompt="Quale template usiamo al suo posto? Dimmi il nome, descrivilo o scrivi «scegli tu».",
    edit_context="Modifica il testo di questo meme mantenendo il template e le foto: {recipe}",
    change_context="Ricrea questo meme su un altro template mantenendo il testo e le foto: {recipe}",
    selected="Hai scelto {name}. Cosa ci scriviamo? Puoi anche lasciarmi inventare la battuta.",
    selection_context="Template selezionato: {slug}. Usalo a meno che non ti chieda altro.",
    expired="Questo pulsante è scaduto. Chiedimi di mostrarti di nuovo il meme.",
    busy="Sto ancora preparando la risposta. Riprova tra poco.",
    help=(
        "🔍 Descrivimi la scena, dimmi il nome del meme o raccontami cosa ti è successo. "
        "Tocca un numero o scrivimi «usa il secondo».\n\n"
        "✍️ Dimmi cosa scrivere o lascia a me la battuta. "
        "Usa i pulsanti per modificare il testo o cambiare template. "
        "«Crea variante» genera una nuova battuta e usa una richiesta.\n\n"
        "📸 Mandami una foto o un album. Puoi darmi le istruzioni anche dopo. Usa /photos per gestire le foto.\n\n"
        "Ricordo fino a {turns} scambi e {photos} foto, finché non mi riavviano.\n\n"
        "/random — Sorprendimi\n/examples — Esempi da provare\n/limits — Richieste rimaste\n/reset — Ricomincia da zero\n"
        "/privacy — Come uso i tuoi dati\n/feedback — Segnala un problema o suggerisci un’idea"
    ),
    feedback="💬 Hai un’idea o hai trovato un errore? Apri il link e racconta cosa ti aspettavi e cosa è successo. "
             "La segnalazione potrebbe essere pubblica. Evita dati personali, foto e chiavi API. "
             "Non inoltro questa chat.",
    feedback_button="Lascia un feedback",
    privacy=(
        "🔒 I tuoi dati su Il Mematore\n\n"
        "Telegram mi consegna messaggi e foto. Uso il tuo ID Telegram e il nome utente per verificare "
        "l’accesso e l’ID per contare le richieste giornaliere.\n\n"
        "Quando mi invii una richiesta, il modello riceve il testo, il contesto recente e le anteprime delle foto. "
        "Il server dei meme riceve i termini di ricerca, i testi e le foto usate per creare il meme.\n\n"
        "Tengo in memoria fino a {turns} scambi, {photos} foto caricate e {turns} risultati interattivi "
        "con i file scaricabili. I dati più recenti sostituiscono i più vecchi. Al riavvio svuoto la memoria.\n\n"
        "Usa /photos per rimuovere foto e file collegati o /reset per azzerare la conversazione. "
        "Restano invariati il conteggio giornaliero, i messaggi su Telegram e i dati già inviati agli altri servizi."
    ),
    examples=(
        "💡 Prova a scrivermi così\n\n"
        "«Trova quel meme del tizio sudato davanti a due pulsanti rossi.»\n\n"
        "«Fammi un meme su una riunione che poteva essere una mail. Scegli tu il template.»\n\n"
        "«Su Drake scrivi “andare a letto presto” sopra e “ancora un episodio” sotto.»\n\n"
        "Poi prova con «tieni la stessa immagine ma cambia l’ultima frase in “ancora una stagione”»."
    ),
    reset="🧹 Ho dimenticato la conversazione e le foto. I messaggi su Telegram e la quota giornaliera restano invariati.",
    limits="📊 Richieste rimaste oggi: {remaining} su {limit}.\nLa quota si rinnova a mezzanotte sul server (UTC{offset}).",
    low_quota="Richieste rimaste oggi: {remaining}. Controlla /limits per i dettagli.",
    unknown_command="Non conosco questo comando. Prova /help o scrivimi che meme vuoi.",
    private="Questo bot è privato. Il tuo ID Telegram è {user_id}.",
    got_photo="Foto ricevuta! Come la usiamo? Con /photos puoi rivedere le tue foto.",
    got_album="Ho ricevuto {count} foto. Come le usiamo? Con /photos puoi vedere i loro numeri.",
    photos_full="Restano disponibili solo le ultime {limit} foto. Puoi rivederle con /photos.",
    no_photos="Non ho foto in memoria per questa chat. Mandami una foto o un album per iniziare.",
    photo_label="Foto {number}",
    gallery="📸 Foto disponibili: {count} su {limit}. Prova «usa la foto {number}». Se le dimentico, rimuovo "
            "anche i file dei meme creati con queste foto. La chat su Telegram resta intatta.",
    forget_button="Dimentica tutte le foto",
    forgotten="Ho rimosso le foto e i file dei meme creati con quelle foto. Ho conservato la cronologia testuale.",
    old_gallery="Questa galleria non è aggiornata. Riapri /photos.",
    unsupported="Posso leggere solo messaggi di testo e foto.",
    bad_picture="Non riesco a leggere questa immagine. Prova a mandarla come foto.",
    too_big="Questa immagine supera i 20 MB.",
    limit_reached="Hai raggiunto il limite di oggi. Controlla /limits per sapere quando si rinnova.",
    failed="Qualcosa è andato storto. Riprova tra poco.",
    working="💭 Sto pensando alla tua richiesta…",
    searching="🔍 Sto cercando il template giusto…",
    rendering="🎨 Sto preparando il tuo meme…",
)


def messages_for(language_code: str | None) -> Messages:
    language = (language_code or "").lower().split("-", 1)[0]
    return IT if language == "it" else EN
