"""Textos en inglés. La clave es el texto en español tal como aparece en el código, dentro de `tr()` o `N_()`.

Un test comprueba que no falta ninguno y que los {huecos} coinciden.
"""

EN = {
    "  ✓ instalado": "  ✓ installed",
    " (simulado)": " (simulated)",
    "(Detalle: {detail})": "(Details: {detail})",
    "A {name} le falta {file}.": "{file} is missing from {name}.",
    "Abrir": "Open",
    "Abrir de nuevo": "Open again",
    "Abrir un documento": "Open a document",
    "Abrir…": "Open…",
    "Ajustes": "Settings",
    "Ajustes…": "Settings…",
    "Aparece en gris y se completa al hacer una pausa.": "It appears in grey and is completed when you pause.",
    "Aquí aparecerá lo que diga…": "What you say will appear here…",
    "Aspecto": "Appearance",
    "Así de fácil": "It's that easy",
    "Atrás": "Back",
    "Audio de diagnóstico guardado en {path}": "Diagnostic audio saved in {path}",
    "Audio y vídeo ({patterns})": "Audio and video ({patterns})",
    "Ayuda": "Help",
    "Añade o cambia demasiadas palabras ({count} de {total}).": "It adds or changes too many words ({count} of {total}).",
    "Aún se está corrigiendo": "Still correcting",
    "Bienvenida a Dictador": "Welcome to Dictador",
    "Cada pausa corta es un verso y cada pausa larga, una estrofa.":
        "Each short pause is a line and each long pause, a stanza.",
    "Cambia demasiado el texto ({pct} de diferencia).": "It changes the text too much ({pct} different).",
    "Cambia el número de versos ({before} → {after}).": "It changes the number of lines ({before} → {after}).",
    "Cambiar el idioma": "Change the language",
    "Cambios del corrector": "Corrector's changes",
    "Cancelando…": "Cancelling…",
    "Cancelar": "Cancel",
    "Capas del modelo en la tarjeta gráfica (-ngl). 99 = todas.": "Model layers on the graphics card (-ngl). 99 = all.",
    "Capas en la tarjeta gráfica": "Layers on the graphics card",
    "Carpeta de los modelos": "Models folder",
    "Cerrar": "Close",
    "Cerrar ya": "Close now",
    "Claro": "Light",
    "Claro como el papel, u oscuro para descansar la vista.": "Light like paper, or dark to rest your eyes.",
    "Clave API no válida.": "Invalid API key.",
    "Colores": "Colours",
    "Como Windows": "Like Windows",
    "Como el que aparece mientras habla.": "Like the text that appears while you speak.",
    "Compruebe que el micrófono está conectado y vuelva a pulsar el botón.":
        "Check that the microphone is plugged in and press the button again.",
    "Copia de seguridad cada": "Backup copy every",
    "Corrección": "Correction",
    "Corrección descartada": "Correction discarded",
    "Corrector: corrigiendo…": "Corrector: correcting…",
    "Corrector: desactivado": "Corrector: turned off",
    "Corrector: listo": "Corrector: ready",
    "Corrector: no disponible": "Corrector: not available",
    "Corrector: no disponible ({detail})": "Corrector: not available ({detail})",
    "Corrector: preparándose…": "Corrector: getting ready…",
    "Corrector: sin configurar": "Corrector: not set up",
    "Corregido": "Corrected",
    "Corregido (mostrando el original)": "Corrected (showing the original)",
    "Corregir de nuevo": "Correct again",
    "Corregir lo que dicto": "Correct what I dictate",
    "Corrige las faltas y la puntuación. Falta descargarlo ({size} MB).":
        "It fixes spelling and punctuation. It still needs to be downloaded ({size} MB).",
    "Corrigiendo…": "Correcting…",
    "Corta": "Short",
    "Cuando termine, pulse «Parar» y después «Guardar».": "When you finish, press «Stop» and then «Save».",
    "Del programa y de lo que dicta. El programa se reinicia para cambiarlo.":
        "For the program and for what you dictate. The program restarts to change it.",
    "Descarga cancelada.": "Download cancelled.",
    "Descargar": "Download",
    "Descargar ({size})": "Download ({size})",
    "Descargar ahora": "Download now",
    "Dictador escribe lo que usted dice en voz alta.\n\nVamos a dejarlo preparado. Solo hay que hacerlo una vez\n"
    "y no tardaremos mucho.":
        "Dictador writes down what you say out loud.\n\nLet's get it ready. You only need to do this once\n"
        "and it won't take long.",
    "Dictador puede repasar lo que usted dicta: quita las faltas, pone la puntuación y limpia los titubeos.\nLo "
    "hace en este ordenador, sin enviar nada a internet.":
        "Dictador can go over what you dictate: it fixes mistakes, adds punctuation and cleans up hesitations.\nIt "
        "does so on this computer, without sending anything to the internet.",
    "Dictando…": "Dictating…",
    "Documento": "Document",
    "Documento PDF (*.pdf)": "PDF document (*.pdf)",
    "Documento de Dictador (*.dictador)": "Dictador document (*.dictador)",
    "Documento de Word (*.docx)": "Word document (*.docx)",
    "Documento de texto (*.txt)": "Text document (*.txt)",
    "Documento nuevo": "New document",
    "Documentos (*.dictador *.dictado *.txt *.md)": "Documents (*.dictador *.dictado *.txt *.md)",
    "Dónde trabaja": "Where it runs",
    "Editado a mano": "Edited by hand",
    "El antivirus ha bloqueado {name}.": "The antivirus has blocked {name}.",
    "El archivo está dañado: {error}": "The file is damaged: {error}",
    "El archivo no es un documento de Dictador.": "The file is not a Dictador document.",
    "El archivo no es un proyecto válido: {error}": "The file is not a valid project: {error}",
    "El archivo no tiene sonido.": "The file has no sound.",
    "El corrector está desactivado. Puede activarlo en «Más» › «Ajustes».":
        "The corrector is turned off. You can turn it on in «More» › «Settings».",
    "El corrector no devolvió texto.": "The corrector returned no text.",
    "El corrector no está configurado.": "The corrector is not set up.",
    "El documento está guardado, pero falta corregir lo último que ha dictado. Si espera un momento, se guardará ya "
    "corregido.":
        "The document is saved, but the last thing you dictated still has to be corrected. If you wait a moment, it "
        "will be saved with the corrections.",
    "El glosario y los párrafos anteriores se añaden solos. Afecta a lo que se corrija a partir de ahora.":
        "The glossary and the previous paragraphs are added automatically. It affects what is corrected from now on.",
    "El micrófono de siempre (predeterminado)": "The usual microphone (default)",
    "El micrófono ha dejado de funcionar.": "The microphone has stopped working.",
    "El modelo agotó los tokens razonando: desactiva el razonamiento o usa otro modelo.":
        "The model used up its tokens reasoning: turn reasoning off or use another model.",
    "El proyecto es de una versión más nueva de Dictador.": "The project is from a newer version of Dictador.",
    "El que está configurado en config.json": "The one set up in config.json",
    "El servidor del corrector no arrancó.": "The corrector's server did not start.",
    "El servidor no encuentra ese modelo o esa ruta (¿falta /v1 en la URL?).":
        "The server cannot find that model or path (is /v1 missing from the URL?).",
    "El servidor no tiene el modelo «{model}».": "The server does not have the model «{model}».",
    "Empezando…": "Starting…",
    "Empezar": "Start",
    "Empezar a escribir": "Start writing",
    "Empezar a hablar": "Start talking",
    "Empezar o parar de hablar": "Start or stop talking",
    "Empezar o parar de hablar  ({key})\nSi lo mantiene pulsado, para al soltarlo.":
        "Start or stop talking  ({key})\nIf you hold it down, it stops when you let go.",
    "En cola para corregir": "Waiting to be corrected",
    "En {folder}": "In {folder}",
    "Entender órdenes de voz": "Understand voice commands",
    "Entendido": "OK",
    "Enviado a la impresora": "Sent to the printer",
    "Error al transcribir: {error}": "Transcription error: {error}",
    "Error del corrector: {error}": "Corrector error: {error}",
    "Error del servidor ({code}): {message}": "Server error ({code}): {message}",
    "Error inesperado: {error}": "Unexpected error: {error}",
    "Es el tamaño más grande": "That's the largest size",
    "Es el tamaño más pequeño": "That's the smallest size",
    "Esa tecla escribe en el documento. Elija una tecla de función (F2…F12) o una combinación con Ctrl o Alt.":
        "That key types into the document. Choose a function key (F2…F12) or a combination with Ctrl or Alt.",
    "Esa tecla ya sirve para «{action}». Elija otra.": "That key is already used for «{action}». Choose another one.",
    "Escribe exactamente lo que dice, sin corregir nada.": "It writes exactly what you say, without correcting anything.",
    "Ese archivo no es de texto.": "That is not a text file.",
    "Esperar": "Wait",
    "Estamos descargando lo que el programa necesita para entender su voz y corregir el texto.\n"
    "Puede tardar unos minutos. No hace falta hacer nada.":
        "We are downloading what the program needs to understand your voice and correct the text.\n"
        "It may take a few minutes. You don't need to do anything.",
    "Estamos descargando lo que el programa necesita para entender su voz.\nPuede tardar unos minutos. No hace "
    "falta hacer nada.":
        "We are downloading what the program needs to understand your voice.\nIt may take a few minutes. You don't "
        "have to do anything.",
    "Examinar…": "Browse…",
    "Exigencia del micrófono (0,1–0,95)": "Microphone strictness (0.1–0.95)",
    "Exportado: {name}": "Exported: {name}",
    "Exportar": "Export",
    "Exportar a otro formato…": "Export to another format…",
    "Exportar como": "Export as",
    "Falta descargar el corrector": "The corrector has not been downloaded",
    "Falta descargar el corrector (Más › Ajustes › Corrector).":
        "The corrector still needs to be downloaded (More › Settings › Corrector).",
    "Formato de exportación no admitido: {suffix}": "Export format not supported: {suffix}",
    "Guardado": "Saved",
    "Guardar": "Save",
    "Guardar con otro nombre…": "Save with another name…",
    "Guardar el audio para diagnóstico": "Save the audio for diagnostics",
    "Guardar el documento": "Save the document",
    "Guardar los cambios": "Save changes",
    "Hay que descargar {size} GB, una sola vez. Mientras esté abierto usará unos 2 GB de memoria.":
        "It needs a {size} GB download, just once. While it is open it will use about 2 GB of memory.",
    "He borrado la última frase": "I've deleted the last sentence",
    "Hoy hace un día precioso": "It's a lovely day today",
    "Imprimir": "Print",
    "Imprimir…": "Print…",
    "Instrucciones del\ncorrector": "Corrector\ninstructions",
    "La descarga es más pequeña: {size} GB. Si cambia de idea, se activa en «Más» › «Ajustes».":
        "The download is smaller: {size} GB. If you change your mind, turn it on in «More» › «Settings».",
    "La longitud cambia un {pct}.": "The length changes by {pct}.",
    "La longitud crece un {pct}.": "The length grows by {pct}.",
    "La tarjeta gráfica es más rápida, pero no funciona bien en todos los equipos.":
        "The graphics card is faster, but it doesn't work well on every computer.",
    "La última vez el programa se cerró sin guardar. Podemos recuperar lo que estaba escribiendo.":
        "Last time the program closed without saving. We can recover what you were writing.",
    "Larga": "Long",
    "Las enumeraciones («primero…, segundo…») se convierten en una lista.":
        "Lists you dictate («first…, second…») become a list.",
    "Las faltas se corrigen solas.": "Mistakes are corrected automatically.",
    "Le escucho. Hable con normalidad.": "I'm listening. Speak normally.",
    "Le escucho…": "I'm listening…",
    "Letra +": "Text +",
    "Letra más grande": "Bigger text",
    "Letra más pequeña": "Smaller text",
    "Letra −": "Text −",
    "Lista": "List",
    "Lo que hace falta para entender su voz sí está. Puede volver a intentarlo o empezar a usar el programa sin "
    "corrector y descargarlo más adelante, en «Más» › «Ajustes».":
        "What is needed to understand your voice is ready. You can try again, or start using the program without "
        "the corrector and download it later, in «More» › «Settings».",
    "Lo que se oyó al dictar:": "What was heard while dictating:",
    "Lo que ya se ha descargado no se pierde: al reintentar, sigue por donde iba.":
        "What has already been downloaded is not lost: trying again continues where it left off.",
    "Los cambios del micrófono se aplican al volver a pulsar «Empezar a hablar».":
        "Microphone changes apply when you press «Start talking» again.",
    "Los dos últimos son el corrector: corrige las faltas y la puntuación en este equipo, sin conexión.":
        "The last two are the corrector: it fixes spelling and punctuation on this computer, offline.",
    "Marcar lo que se ha corregido": "Highlight what was corrected",
    "Mi documento": "My document",
    "Micrófono": "Microphone",
    "Micrófono y dictado": "Microphone and dictation",
    "Modelos": "Models",
    "Modelos instalados en:": "Models installed in:",
    "Modelos listos.": "Models ready.",
    "Modificadas por usted.": "Changed by you.",
    "Modo Lista": "List mode",
    "Modo Poesía": "Poetry mode",
    "Modo Texto": "Text mode",
    "Mostrar la corrección": "Show the correction",
    "Mostrar las opciones avanzadas": "Show advanced options",
    "Más": "More",
    "Más alto: hace falta una voz más clara para empezar a escribir (menos ruido).":
        "Higher: a clearer voice is needed to start writing (less noise).",
    "Más opciones": "More options",
    "Más tarde": "Later",
    "No es un archivo de audio que se pueda leer.": "It is not an audio file that can be read.",
    "No guardar": "Don't save",
    "No hay ninguna frase que borrar": "There's no sentence to delete",
    "No hay ningún puerto libre para el corrector.": "There is no free port for the corrector.",
    "No hay sitio en el disco: hacen falta {needed} GB y quedan {free} GB.":
        "There isn't enough disk space: {needed} GB are needed and {free} GB are left.",
    "No he entendido un trozo; siga hablando.": "I didn't catch a bit; keep talking.",
    "No he oído ninguna voz en la grabación": "I didn't hear any voice in the recording",
    "No he podido empezar a escuchar": "I couldn't start listening",
    "No oigo el micrófono": "I can't hear the microphone",
    "No queda sitio en el disco.": "The disk is full.",
    "No se encuentra el modelo: {path}": "Model not found: {path}",
    "No se encuentra llama-server: {path}": "llama-server not found: {path}",
    "No se ha elegido ninguna tecla.": "No key has been chosen.",
    "No se ha podido comprobar que {host} es quien dice ser. Mire si la fecha y la hora de Windows son correctas, o "
    "si un antivirus vigila las conexiones.":
        "It was not possible to check that {host} is who it says it is. See whether the date and time in Windows "
        "are right, or whether an antivirus is watching the connections.",
    "No se ha podido descargar": "The download didn't work",
    "No se ha podido descargar el corrector": "The corrector could not be downloaded",
    "No se ha podido exportar": "It couldn't be exported",
    "No se ha podido guardar": "It couldn't be saved",
    "No se ha podido recuperar": "It couldn't be recovered",
    "No se ha podido transcribir": "It couldn't be transcribed",
    "No se pudo descargar: {error}": "The download failed: {error}",
    "No se puede abrir ese documento": "That document can't be opened",
    "No se puede conectar con el servidor.": "Cannot connect to the server.",
    "No se puede empezar a dictar: {error}": "Cannot start dictating: {error}",
    "No se puede leer el archivo: {error}": "Cannot read the file: {error}",
    "No, empezar de cero": "No, start from scratch",
    "No, escribir tal como se oye": "No, write it just as it is heard",
    "Nombres de personas, lugares y palabras poco corrientes de este documento, uno por línea.\nSe guardan con él y "
    "se suman a los que haya en Ajustes para todos los documentos.":
        "Names of people, places and unusual words in this document, one per line.\nThey are saved with it and "
        "added to the ones in Settings for every document.",
    "Nombres para todos\nlos documentos": "Names for every\ndocument",
    "Nombres y palabras especiales": "Special names and words",
    "Nombres y palabras especiales…": "Names and special words…",
    "Normal": "Normal",
    "Nuevo": "New",
    "Nuevo párrafo": "New paragraph",
    "Ocultar las opciones avanzadas": "Hide advanced options",
    "Oscuro": "Dark",
    "Para cambiar el idioma hay que reiniciar Dictador. Si tiene algo sin guardar, se le preguntará antes.":
        "Dictador has to restart to change the language. If you have anything unsaved, you'll be asked first.",
    "Para dictar hacen falta dos modelos que funcionan en su equipo, sin conexión. Se descargan una sola vez "
    "desde Hugging Face y se verifica su integridad.":
        "Dictation needs two models that run on your computer, offline. They are downloaded once from Hugging "
        "Face and checked for integrity.",
    "Para empezar un párrafo nuevo, pulse «Nuevo párrafo»,\nhaga una pausa larga o diga «punto y aparte».":
        "To start a new paragraph, press «New paragraph»,\npause for a while or say «new paragraph».",
    "Parar": "Stop",
    "Pausa que cierra la frase": "Pause that ends a sentence",
    "Poesía": "Poetry",
    "Poesía: pausa que cierra el verso": "Poetry: pause that ends a line",
    "Poesía: pausa que cierra la estrofa": "Poetry: pause that ends a stanza",
    "Preparando el micrófono…": "Getting the microphone ready…",
    "Preparando todo": "Getting everything ready",
    "Preparando…": "Getting ready…",
    "Procesador": "Processor",
    "Pruebe a guardarlo en otra carpeta.": "Try saving it in another folder.",
    "Pulse el botón y diga cualquier cosa en voz alta, por ejemplo:\n«{phrase}»":
        "Press the button and say anything out loud, for example:\n«{phrase}»",
    "Pulse el botón y empiece a hablar": "Press the button and start talking",
    "Pulse en la casilla y luego la tecla. Un toque empieza y otro para; si la mantiene pulsada, para al soltarla.":
        "Click the box and then press the key. One tap starts and another stops; if you hold it down, it stops "
        "when you let go.",
    "Pulse «Empezar a hablar» (o la tecla {key})\ny hable con normalidad. Verá aparecer lo que dice.":
        "Press «Start talking» (or the {key} key)\nand speak normally. You'll see what you say appear.",
    "Pulse «Empezar a hablar» y diga lo que quiera escribir.\nTambién puede escribir aquí con el teclado.":
        "Press «Start talking» and say what you want to write.\nYou can also type here with the keyboard.",
    "Pulse «Parar» antes de transcribir otro archivo.": "Press «Stop» before transcribing another file.",
    "Párrafo nuevo": "New paragraph",
    "Quita demasiado texto ({count} de {total} palabras).": "It removes too much text ({count} of {total} words).",
    "Quita las faltas y pone la puntuación. Si lo apaga, se escribe tal como se oye y no hay que descargar nada más.":
        "It fixes mistakes and adds punctuation. If you turn it off, everything is written just as it is heard and "
        "nothing else has to be downloaded.",
    "Recuperar": "Recover",
    "Reiniciar ahora": "Restart now",
    "Reintentar": "Try again",
    "Reintentar los párrafos sin corregir": "Retry uncorrected paragraphs",
    "Respuesta vacía del servidor.": "Empty response from the server.",
    "Restaurar": "Reset",
    "Restaurar el original": "Restore the original",
    "Revertir al original": "Revert to the original",
    "Salir": "Quit",
    "Se ha cortado la conexión con {host}. Compruebe que el ordenador está conectado a internet.":
        "The connection to {host} was lost. Check that the computer is connected to the internet.",
    "Se volverán a corregir todos los párrafos dictados que no haya cambiado a mano, partiendo de lo que se oyó al "
    "dictar.":
        "Every dictated paragraph you haven't changed by hand will be corrected again, starting from what was heard "
        "while dictating.",
    "Seguir sin el corrector": "Go on without the corrector",
    "Seguir sin esperar": "Go on without waiting",
    "Servidor externo": "External server",
    "Si a veces se le corta el párrafo mientras piensa, elija «Larga».":
        "If the paragraph sometimes ends while you're thinking, choose «Long».",
    "Si no lo guarda, lo escrito desde la última vez que guardó se perderá.":
        "If you don't save it, what you've written since you last saved will be lost.",
    "Si se equivoca al hablar, no pasa nada: diga la frase bien\ny el programa se queda con lo último.":
        "If you make a mistake while talking, don't worry: say the sentence again\nand the program keeps the "
        "last one.",
    "Siguiente": "Next",
    "Silencio para empezar un párrafo": "Silence to start a paragraph",
    "Sin corregir": "No correction",
    "Solo el texto": "Text only",
    "Son las de serie.": "These are the defaults.",
    "Son {size} MB y solo hay que hacerlo una vez. Hasta entonces se escribirá lo que diga, sin corregir.":
        "It's {size} MB and you only need to do it once. Until then, what you say will be written without "
        "corrections.",
    "Sustituir": "Replace",
    "Sí, corregir lo que dicte": "Yes, correct what I dictate",
    "Tamaño de la letra": "Text size",
    "Tamaño de letra: {size}": "Text size: {size}",
    "También con los botones «Letra −» y «Letra +».": "Also with the «Text −» and «Text +» buttons.",
    "Tarjeta gráfica": "Graphics card",
    "Tecla para hablar": "Key to talk",
    "Termina el párrafo y empieza otro (también puede decir «punto y aparte»)  (Ctrl+Intro)":
        "Ends the paragraph and starts another one (you can also say «new paragraph»)  (Ctrl+Enter)",
    "Terminando de corregir…": "Finishing the corrections…",
    "Texto": "Text",
    "Texto en cursiva": "Italic text",
    "Texto normal, tal como se oye.": "Normal text, just as it is heard.",
    "Texto normal: se corrigen solas las faltas y la puntuación.":
        "Normal text: spelling and punctuation are corrected automatically.",
    "Tiempo de espera agotado.": "Timed out.",
    "Todos los archivos (*)": "All files (*)",
    "Transcribiendo «{name}»… {percent} %": "Transcribing «{name}»… {percent}%",
    "Transcribir archivos de audio": "Transcribe audio files",
    "Transcribir archivos de audio…": "Transcribe audio files…",
    "Transcripción detenida": "Transcription stopped",
    "Transcripción terminada": "Transcription finished",
    "Título añadido": "Title added",
    "Un nombre por línea": "One name per line",
    "Unos 2 segundos de silencio": "About 2 seconds of silence",
    "Unos 2,5 segundos": "About 2.5 seconds",
    "Unos 4 segundos": "About 4 seconds",
    "Vamos a probar el micrófono": "Let's test the microphone",
    "Ver cambios…": "See changes…",
    "Ver la explicación otra vez": "See the explanation again",
    "Ver lo que digo mientras hablo": "See what I say while I talk",
    "Volver a F9": "Back to F9",
    "Volver a corregir": "Correct again",
    "Volver a corregir todo": "Correct everything again",
    "Volver a corregir todo el documento": "Correct the whole document again",
    "Vuelva a intentarlo. Si sigue pasando, reinicie el programa.":
        "Try again. If it keeps happening, restart the program.",
    "Windows no deja guardar {name}. Puede que un antivirus lo esté bloqueando.":
        "Windows won't let {name} be saved. An antivirus may be blocking it.",
    "Ya está todo descargado. Ahora vamos a probar el micrófono.":
        "Everything is downloaded. Now let's test the microphone.",
    "Ya hay un documento con ese nombre": "There is already a document with that name",
    "Ya puede escribir con la voz.\n\nSi alguna vez quiere volver a ver esta explicación,\npulse «Más» y luego «Ayuda».":
        "You can now write with your voice.\n\nIf you ever want to see this explanation again,\npress «More» and "
        "then «Help».",
    "llama-server no respondió a tiempo.": "llama-server did not respond in time.",
    "llama-server se cerró al arrancar (mira {path}).": "llama-server closed while starting (see {path}).",
    "{done} de {total} MB": "{done} of {total} MB",
    "{host} no ha dejado descargar {name} (error {code}).":
        "{host} did not allow {name} to be downloaded (error {code}).",
    "{name} no ha pasado la verificación de integridad (descarga corrupta).":
        "{name} failed the integrity check (corrupted download).",
    "{title} — {size} · licencia {license}": "{title} — {size} · licence {license}",
    "{what} — {done} de {total}": "{what} — {done} of {total}",
    "¡Hola!": "Hello!",
    "¡Todo listo!": "All set!",
    "¡Todo preparado!": "Everything's ready!",
    "«punto y aparte», «borra la última frase», «título: …»":
        "«new paragraph», «delete last sentence», «title: …»",
    "¿Está ese documento abierto en otro programa? Ciérrelo y vuelva a probar.":
        "Is that document open in another program? Close it and try again.",
    "¿No le oye? Elegir otro micrófono": "Can't hear you? Choose another microphone",
    "¿Quiere guardar lo que ha escrito?": "Do you want to save what you've written?",
    "¿Quiere que se corrijan las faltas?": "Do you want mistakes to be corrected?",
    "¿Quiere sustituir «{name}»?": "Do you want to replace «{name}»?",
    "¿Recuperamos lo que estaba escribiendo?": "Shall we recover what you were writing?",
    "¿Volver a corregir todo?": "Correct everything again?",
    "✓  Instalado. Corrige las faltas y la puntuación en este equipo.":
        "✓  Installed. It fixes spelling and punctuation on this computer.",
    "✓  ¡Muy bien! El micrófono funciona y le oigo bien.": "✓  Great! The microphone works and I can hear you well.",
}
