/*!
 * artifact-comments: Figma-style comments for any static HTML page.
 *
 * Drop one tag into a page served next to the /api/comments endpoint:
 *   <script src="/artifact-comments.js" data-slug="my-page" defer></script>
 *
 * Readers click "Comment", click any part of the page, type a name and a
 * comment. Everyone who opens the page sees the numbered pin on that exact
 * spot, can open the thread and reply. See README.md for the full contract.
 *
 * Rules kept: the UI lives in a Shadow DOM on <html>; keys typed in it never
 * reach the page; a refresh never rebuilds a textarea; a comment whose part is
 * gone says so.
 *
 * Deleting: the server returns a delete key with each new comment, and this
 * browser keeps it, so the author can delete their own comment. The page owner
 * opens any page once with ?ac-owner=<owner key> to delete any comment on that
 * site; ?ac-owner= (empty) leaves owner mode.
 */
(function () {
	'use strict';
	if (window.__artifactCommentsLoaded) return;
	window.__artifactCommentsLoaded = true;

	// ---------------------------------------------------------------- config
	var VERSION = '2.0.0';    // keep in step with VERSION, CHANGELOG.md and assets/server/package.json
	var script = document.currentScript || {};
	var ds = script.dataset || {};
	function A() { return window.ArtifactComments || {}; } // read late: a page may register after us
	var API = ds.api || A().api || '/api/comments';
	var SLUG = ds.slug || A().slug || slugFromPath();
	var POSITION = ds.position || A().position || 'right'; // 'right' | 'left'
	var CHANGELOG = ds.changelog || A().changelog ||
		'https://github.com/BrianArfi/artifact-comments/blob/main/CHANGELOG.md';
	var ICON_CHAT = '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path fill="currentColor" d="M4 4h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-5 4v-4H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z"/></svg>';
	var ICON_PLUS = '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path fill="currentColor" d="M11 5h2v6h6v2h-6v6h-2v-6H5v-2h6z"/></svg>';
	var POLL_MS = 30000;
	var NAME_KEY = 'artifact-comments:name';
	var PINS_KEY = 'artifact-comments:pins-hidden:' + SLUG; // per page: hiding pins on one page must not hide them on the next
	var PENDING_KEY = 'artifact-comments:pending:' + SLUG;
	var KEYS_KEY = 'artifact-comments:keys:' + SLUG;      // id -> delete key, for comments posted here
	var OWNER_KEY = 'artifact-comments:owner';             // per site: one owner key covers every page

	function slugFromPath() {
		var last = location.pathname.split('/').filter(Boolean).pop() || 'index';
		return last.replace(/\.html?$/i, '').toLowerCase()
			.replace(/[^a-z0-9-]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 80) || 'index';
	}

	// ---------------------------------------------------------------- state
	var server = [];          // comments as the server last returned them
	var mine = {};            // id -> comment I posted this session (covers a stale read)
	var pending = loadPending(); // not yet accepted by the server
	// File mode: no server. Comments stay in this browser until they are sent back.
	var FILE = API === 'off' || (location.protocol === 'file:' && !/^https?:/i.test(API));
	var LOCAL_KEY = 'artifact-comments:local:' + SLUG, GONE_KEY = 'artifact-comments:deleted:' + SLUG;
	var local = [], removed = {}, unsaved = false, offline = false, snapshot = null;
	var threads = [];         // derived: [{root, replies, n}]
	var picking = false;
	var panelOpen = false;
	var pinsHidden = localStorage.getItem(PINS_KEY) === '1';
	var openId = null;        // thread shown in the bubble
	var composer = null;      // {anchor, state, where, x, y} while writing a new comment
	var hoverEl = null;
	var flashEl = null, flashUntil = 0;
	var lastFetch = 0, lastSig = '';
	var keys = loadJson(KEYS_KEY, {});
	var gone = {};            // id -> time deleted here; hidden until a stale read catches up
	var ownerKey = takeOwnerKey();
	var filter = 'open';      // list and pins: 'open' | 'done' | 'all'

	var LINK = /^#ac-([a-z0-9-]+)$/i; // a link to one comment
	var linkId = (LINK.exec(location.hash) || [])[1] || null;

	// ---------------------------------------------------------------- texts
	// one line per language, the values in the order of KEYS, split by |
	var KEYS = (
		'comments comment cancel close reply post open done all markDone reopen doneText reopenText nameFirst ' +
		'suggestSwitch newText suggestText remove placeChanged movedNote copyLink copied copyFail fileNote ' +
		'offNote unsavedNote copyAll saveFile saveData sumHead on change to noneOpen noneDone openCount ' +
		'allComments addTitle pick sending waiting notSent unsent retry discard del delOwner delOwn delAsk ' +
		'delAsk1 delAskN notDeleted dropUnsent dropAsk showPins hidePins reply1 replyN empty whatsNew ' +
		'ownerMode exit closeEsc cancelEsc gonePart yourName as changeName replyHint postHint newComment ' +
		'write thread pinLabel justNow mAgo hAgo dAgo').split(' ');
	var STR = {
		en: "Comments|Comment|Cancel|Close|Reply|Post|Open|Done|All|Mark as done|Reopen|Done|Reopened|Write your name first.|Suggest new text|New text|Suggested a change|(delete these words)|place changed|The page changed here. This is the closest place.|Copy link|Copied.|Select the text below and copy it.|Only you can see these. Send them back when you are done.|The comment server does not answer. What you write is kept in this browser. You can send it yourself:|This browser cannot keep comments. Copy or save them before you close the page.|Copy all|Save file|Save data (JSON)|Comments on {n}|, on |change|to|No open comments.|Nothing is marked done yet.|{n} open|All comments|Comment on a part of the page|Click any part of the page to comment|Sending…|Waiting for the comment above to save…|Not sent. |not sent|Retry|Discard|Delete|Delete (page owner)|Delete your comment|Delete this comment?|Delete this comment and its 1 reply?|Delete this comment and its {n} replies?|Not deleted: |Discard this unsent comment?|Discard this comment?|Show pins|Hide pins|1 reply|{n} replies|No comments yet. Press Comment, click any part of the page, and write. Everyone who opens this page sees it, and can reply.|What's new|Owner mode|exit|Close (Esc)|Cancel (Esc)|This part is not on the page any more, or the page changed since. The comment is below.|Your name|as|change|Ctrl + Enter to send|Ctrl + Enter to post|New comment|Write a comment|Comment thread {n}|Comment {n}|just now|{n}m ago|{n}h ago|{n}d ago",
		id: "Komentar|Komentari|Batal|Tutup|Balas|Kirim|Belum beres|Beres|Semua|Tandai beres|Buka lagi|Sudah beres|Dibuka lagi|Isi nama dulu, ya.|Usul teks pengganti|Teks baru|Usul ganti teks|(hapus kata ini)|tempatnya berubah|Bagian ini sudah berubah. Ini tempat yang paling dekat.|Salin link|Sudah disalin.|Blok teks di bawah, lalu salin.|Cuma kamu yang bisa lihat komentar ini. Kalau sudah selesai, kirim balik ke pembuat halaman.|Server komentar belum bisa dihubungi. Tulisanmu tersimpan di browser ini, bisa dikirim sendiri:|Browser ini tidak bisa menyimpan komentar. Salin atau simpan dulu sebelum halaman ditutup.|Salin semua|Simpan file|Simpan data (JSON)|Komentar di {n}|, di bagian |ganti|jadi|Semua komentar sudah beres.|Belum ada yang ditandai beres.|{n} belum beres|Semua komentar|Komentari bagian tertentu di halaman|Klik bagian halaman yang mau dikomentari|Mengirim…|Menunggu komentar di atasnya tersimpan…|Belum terkirim. |belum terkirim|Coba lagi|Buang|Hapus|Hapus (sebagai pemilik halaman)|Hapus komentarmu|Hapus komentar ini?|Hapus komentar ini beserta 1 balasannya?|Hapus komentar ini beserta {n} balasannya?|Gagal dihapus: |Buang komentar yang belum terkirim ini?|Buang komentar yang sedang ditulis?|Tampilkan pin|Sembunyikan pin|1 balasan|{n} balasan|Belum ada komentar. Tekan Komentari, klik bagian halaman yang dimaksud, lalu tulis. Semua yang membuka halaman ini bisa membaca dan membalas.|Yang baru|Mode pemilik|keluar|Tutup (Esc)|Batal (Esc)|Bagian ini sudah tidak ada di halaman, atau halamannya sudah berubah. Komentarnya ada di bawah.|Nama kamu|sebagai|ganti|Ctrl + Enter untuk kirim|Ctrl + Enter untuk kirim|Komentar baru|Tulis komentar|Percakapan komentar {n}|Komentar {n}|baru saja|{n} mnt lalu|{n} jam lalu|{n} hari lalu",
		es: "Comentarios|Comentar|Cancelar|Cerrar|Responder|Publicar|Abiertos|Resueltos|Todos|Resolver|Reabrir|Resuelto|Reabierto|Escribe antes tu nombre.|Sugerir otro texto|Texto nuevo|Sugiere un cambio|(borrar estas palabras)|cambió de sitio|La página cambió aquí. Este es el lugar más cercano.|Copiar enlace|Copiado.|Selecciona el texto y cópialo.|Solo tú ves esto. Envíalo de vuelta al terminar.|El servidor no responde. Tu texto se guarda en este navegador. Puedes enviarlo tú:|Este navegador no puede guardar. Copia o guarda antes de cerrar.|Copiar todo|Guardar archivo|Guardar datos (JSON)|Comentarios en {n}|, en |cambiar|por|No hay comentarios abiertos.|Aún no hay nada resuelto.|{n} abiertos|Todos los comentarios|Comentar una parte de la página|Haz clic en lo que quieras comentar|Enviando…|Esperando que se guarde el de arriba…|No enviado. |sin enviar|Reintentar|Descartar|Borrar|Borrar (dueño de la página)|Borrar tu comentario|¿Borrar este comentario?|¿Borrar este comentario y su respuesta?|¿Borrar este comentario y sus {n} respuestas?|No se borró: |¿Descartar este comentario sin enviar?|¿Descartar este comentario?|Mostrar pines|Ocultar pines|1 respuesta|{n} respuestas|Aún no hay comentarios. Pulsa Comentar, haz clic en la página y escribe. Quien abra la página lo verá.|Novedades|Modo dueño|salir|Cerrar (Esc)|Cancelar (Esc)|Esta parte ya no está en la página. El comentario está abajo.|Tu nombre|como|cambiar|Ctrl + Enter para enviar|Ctrl + Enter para publicar|Nuevo comentario|Escribe un comentario|Hilo del comentario {n}|Comentario {n}|ahora|hace {n} min|hace {n} h|hace {n} d",
		pt: "Comentários|Comentar|Cancelar|Fechar|Responder|Publicar|Abertos|Resolvidos|Todos|Resolver|Reabrir|Resolvido|Reaberto|Escreva seu nome antes.|Sugerir outro texto|Novo texto|Sugeriu uma mudança|(apagar estas palavras)|mudou de lugar|A página mudou aqui. Este é o lugar mais próximo.|Copiar link|Copiado.|Selecione o texto e copie.|Só você vê isto. Envie de volta quando terminar.|O servidor não responde. O texto fica neste navegador. Você pode enviá-lo:|Este navegador não consegue guardar. Copie ou salve antes de fechar.|Copiar tudo|Salvar arquivo|Salvar dados (JSON)|Comentários em {n}|, em |trocar|por|Nenhum comentário aberto.|Nada resolvido ainda.|{n} abertos|Todos os comentários|Comentar uma parte da página|Clique no que quer comentar|Enviando…|Esperando salvar o comentário acima…|Não enviado. |não enviado|Tentar de novo|Descartar|Excluir|Excluir (dono da página)|Excluir seu comentário|Excluir este comentário?|Excluir este comentário e a resposta?|Excluir este comentário e as {n} respostas?|Não excluído: |Descartar este comentário não enviado?|Descartar este comentário?|Mostrar pinos|Ocultar pinos|1 resposta|{n} respostas|Ainda não há comentários. Toque em Comentar, clique na página e escreva. Quem abrir a página verá.|Novidades|Modo dono|sair|Fechar (Esc)|Cancelar (Esc)|Esta parte não está mais na página. O comentário está abaixo.|Seu nome|como|mudar|Ctrl + Enter para enviar|Ctrl + Enter para publicar|Novo comentário|Escreva um comentário|Conversa do comentário {n}|Comentário {n}|agora|há {n} min|há {n} h|há {n} d",
		fr: "Commentaires|Commenter|Annuler|Fermer|Répondre|Publier|Ouverts|Résolus|Tous|Résoudre|Rouvrir|Résolu|Rouvert|Écrivez d’abord votre nom.|Proposer un autre texte|Nouveau texte|Propose une modification|(supprimer ces mots)|déplacé|La page a changé ici. Voici l’endroit le plus proche.|Copier le lien|Copié.|Sélectionnez le texte et copiez-le.|Vous seul les voyez. Renvoyez-les quand vous avez fini.|Le serveur ne répond pas. Votre texte reste dans ce navigateur. Vous pouvez l’envoyer :|Ce navigateur ne peut rien garder. Copiez ou enregistrez avant de fermer.|Tout copier|Enregistrer|Données (JSON)|Commentaires sur {n}|, sur |remplacer|par|Aucun commentaire ouvert.|Rien n’est encore résolu.|{n} ouverts|Tous les commentaires|Commenter une partie de la page|Cliquez sur ce que vous voulez commenter|Envoi…|En attente du commentaire ci-dessus…|Non envoyé. |non envoyé|Réessayer|Abandonner|Supprimer|Supprimer (propriétaire)|Supprimer votre commentaire|Supprimer ce commentaire ?|Supprimer ce commentaire et sa réponse ?|Supprimer ce commentaire et ses {n} réponses ?|Non supprimé : |Abandonner ce commentaire non envoyé ?|Abandonner ce commentaire ?|Afficher les repères|Masquer les repères|1 réponse|{n} réponses|Aucun commentaire. Appuyez sur Commenter, cliquez sur la page et écrivez. Tous ses lecteurs le verront.|Nouveautés|Mode propriétaire|quitter|Fermer (Échap)|Annuler (Échap)|Cette partie n’est plus sur la page. Le commentaire est ci-dessous.|Votre nom|en tant que|changer|Ctrl + Entrée pour envoyer|Ctrl + Entrée pour publier|Nouveau commentaire|Écrivez un commentaire|Fil du commentaire {n}|Commentaire {n}|à l’instant|il y a {n} min|il y a {n} h|il y a {n} j",
		de: "Kommentare|Kommentieren|Abbrechen|Schließen|Antworten|Senden|Offen|Erledigt|Alle|Erledigen|Wieder öffnen|Erledigt|Wieder geöffnet|Bitte erst den Namen eingeben.|Neuen Text vorschlagen|Neuer Text|Änderung vorgeschlagen|(diese Wörter löschen)|Stelle geändert|Die Seite wurde hier geändert. Dies ist die nächste Stelle.|Link kopieren|Kopiert.|Text markieren und kopieren.|Nur du siehst das. Schick es zurück, wenn du fertig bist.|Der Server antwortet nicht. Dein Text bleibt in diesem Browser. Du kannst ihn selbst senden:|Dieser Browser kann nichts speichern. Vor dem Schließen kopieren oder sichern.|Alles kopieren|Datei speichern|Daten (JSON)|Kommentare zu {n}|, bei |ändere|in|Keine offenen Kommentare.|Noch nichts erledigt.|{n} offen|Alle Kommentare|Einen Teil der Seite kommentieren|Klicke auf die Stelle zum Kommentieren|Wird gesendet…|Wartet auf den Kommentar darüber…|Nicht gesendet. |nicht gesendet|Erneut|Verwerfen|Löschen|Löschen (Seiteninhaber)|Deinen Kommentar löschen|Diesen Kommentar löschen?|Kommentar und 1 Antwort löschen?|Kommentar und {n} Antworten löschen?|Nicht gelöscht: |Nicht gesendeten Kommentar verwerfen?|Diesen Kommentar verwerfen?|Pins zeigen|Pins ausblenden|1 Antwort|{n} Antworten|Noch keine Kommentare. Auf Kommentieren drücken, eine Stelle anklicken und schreiben. Alle Leser sehen es.|Neuigkeiten|Inhabermodus|beenden|Schließen (Esc)|Abbrechen (Esc)|Diese Stelle gibt es nicht mehr. Der Kommentar steht unten.|Dein Name|als|ändern|Strg + Enter zum Senden|Strg + Enter zum Senden|Neuer Kommentar|Kommentar schreiben|Kommentarverlauf {n}|Kommentar {n}|gerade eben|vor {n} Min.|vor {n} Std.|vor {n} T.",
		ja: "コメント|コメント|キャンセル|閉じる|返信|投稿|未解決|解決済み|すべて|解決にする|再開|解決しました|再開しました|先に名前を入力してください。|修正を提案|新しい文|修正を提案しました|（この語を削除）|位置が変わりました|ここは変更されました。最も近い場所です。|リンクをコピー|コピーしました。|下の文を選んでコピーしてください。|これはあなたにだけ見えます。終わったら送り返してください。|サーバーが応答しません。内容はこのブラウザーに保存されます。自分で送れます:|このブラウザーは保存できません。閉じる前にコピーか保存を。|すべてコピー|ファイル保存|データ保存 (JSON)|{n} へのコメント|、場所: |変更:|→|未解決のコメントはありません。|解決済みはまだありません。|未解決 {n} 件|すべてのコメント|ページの一部にコメント|コメントする場所をクリック|送信中…|上のコメントの保存を待っています…|未送信です。 |未送信|再試行|破棄|削除|削除 (ページ所有者)|自分のコメントを削除|このコメントを削除しますか？|このコメントと返信 1 件を削除しますか？|このコメントと返信 {n} 件を削除しますか？|削除できません: |未送信のコメントを破棄しますか？|このコメントを破棄しますか？|ピンを表示|ピンを隠す|返信 1 件|返信 {n} 件|まだコメントはありません。「コメント」を押し、場所をクリックして書いてください。開いた人全員に見えます。|更新情報|所有者モード|終了|閉じる (Esc)|キャンセル (Esc)|この部分はもうページにありません。コメントは下にあります。|お名前|名前:|変更|Ctrl + Enter で送信|Ctrl + Enter で投稿|新しいコメント|コメントを書く|コメントスレッド {n}|コメント {n}|たった今|{n}分前|{n}時間前|{n}日前",
		ar: "التعليقات|تعليق|إلغاء|إغلاق|رد|نشر|مفتوحة|منتهية|الكل|إنهاء|إعادة فتح|تم|أعيد فتحه|اكتب اسمك أولا.|اقتراح نص جديد|النص الجديد|اقترح تعديلا|(حذف هذه الكلمات)|تغير الموضع|تغيرت الصفحة هنا. هذا أقرب موضع.|نسخ الرابط|تم النسخ.|حدد النص أدناه وانسخه.|أنت فقط ترى هذا. أرسله عند الانتهاء.|الخادم لا يرد. ما تكتبه محفوظ في هذا المتصفح. يمكنك إرساله بنفسك:|هذا المتصفح لا يستطيع الحفظ. انسخ أو احفظ قبل الإغلاق.|نسخ الكل|حفظ ملف|حفظ البيانات (JSON)|تعليقات على {n}|، في |تغيير|إلى|لا توجد تعليقات مفتوحة.|لا شيء منته بعد.|المفتوحة: {n}|كل التعليقات|علق على جزء من الصفحة|انقر على الجزء المراد التعليق عليه|جار الإرسال…|بانتظار حفظ التعليق السابق…|لم يرسل. |لم يرسل|إعادة|تجاهل|حذف|حذف (مالك الصفحة)|حذف تعليقك|حذف هذا التعليق؟|حذف هذا التعليق ورده؟|حذف هذا التعليق وردوده ({n})؟|لم يحذف: |تجاهل هذا التعليق غير المرسل؟|تجاهل هذا التعليق؟|إظهار العلامات|إخفاء العلامات|رد واحد|الردود: {n}|لا توجد تعليقات بعد. اضغط «تعليق» وانقر على أي جزء واكتب. يراه كل من يفتح الصفحة.|الجديد|وضع المالك|خروج|إغلاق (Esc)|إلغاء (Esc)|هذا الجزء لم يعد في الصفحة. التعليق أدناه.|اسمك|باسم|تغيير|Ctrl + Enter للإرسال|Ctrl + Enter للنشر|تعليق جديد|اكتب تعليقا|نقاش التعليق {n}|التعليق {n}|الآن|قبل {n} د|قبل {n} س|قبل {n} ي"
	};
	// data-ac-lang on the script tag, else <html lang>, else the browser. English for any other language.
	var LANG = String(ds.acLang || document.documentElement.lang || navigator.language || '').split(/[-_]/)[0].toLowerCase();
	if (LANG === 'in') LANG = 'id';
	if (!STR[LANG]) LANG = 'en';
	var EN = STR.en.split('|'), OWN = STR[LANG].split('|');
	function T(k, n) {
		var own = A().strings || {}, i = KEYS.indexOf(k);
		var s = own[k] != null ? own[k] : OWN[i] != null ? OWN[i] : EN[i];
		return n == null ? s : String(s).replace('{n}', n);
	}

	function loadJson(k, d) {
		try { var v = JSON.parse(localStorage.getItem(k) || 'null'); return v && typeof v === 'object' ? v : d; } catch (e) { return d; }
	}
	function saveKeys() { try { localStorage.setItem(KEYS_KEY, JSON.stringify(keys)); } catch (e) {} }
	// ?ac-owner=<key> turns owner mode on for this site, ?ac-owner= turns it off.
	// The key is taken out of the address bar at once, so it is not shared by accident.
	function takeOwnerKey() {
		var stored = '';
		try { stored = localStorage.getItem(OWNER_KEY) || ''; } catch (e) {}
		var u;
		try { u = new URL(location.href); } catch (e) { return stored; }
		if (!u.searchParams.has('ac-owner')) return stored;
		stored = u.searchParams.get('ac-owner').trim();
		try { if (stored) localStorage.setItem(OWNER_KEY, stored); else localStorage.removeItem(OWNER_KEY); } catch (e) {}
		u.searchParams.delete('ac-owner');
		try { history.replaceState(history.state, '', u.pathname + u.search + u.hash); } catch (e) {}
		return stored;
	}

	function loadPending() {
		try { return JSON.parse(localStorage.getItem(PENDING_KEY) || '[]'); } catch (e) { return []; }
	}
	function savePending() {
		try { localStorage.setItem(PENDING_KEY, JSON.stringify(pending)); } catch (e) {}
	}
	function getName() { try { return localStorage.getItem(NAME_KEY) || ''; } catch (e) { return ''; } }
	function setName(v) { try { localStorage.setItem(NAME_KEY, v); } catch (e) {} }

	// Older records carry {sel, ctx, flow}; normalise them to the current shape.
	function norm(c) {
		var a = c.anchor || {};
		return {
			id: c.id, parent: c.parent || null, name: c.name || 'anonymous', text: c.text || '',
			at: c.at || new Date().toISOString(),
			where: c.where || c.ctx || '',
			anchor: { sel: a.sel || c.sel || '', text: a.text || '', tag: a.tag || '',
								fx: num(a.fx, 0.5), fy: num(a.fy, 0.5), quote: a.quote || '', at: a.at, pre: a.pre || '', post: a.post || '' },
			suggest: c.suggest && typeof c.suggest.from === 'string' ? c.suggest : null,
			state: c.state || (c.flow ? { flow: c.flow } : null),
			mark: c.mark === 'done' || c.mark === 'open' ? c.mark : null,
			status: c.status || null
		};
	}
	function num(v, d) { return typeof v === 'number' && isFinite(v) ? Math.min(1, Math.max(0, v)) : d; }

	function allComments() {
		var byId = {};
		server.forEach(function (c) { if (!gone[c.id]) byId[c.id] = norm(c); });
		Object.keys(mine).forEach(function (id) { if (!byId[id] && !gone[id]) byId[id] = norm(mine[id]); });
		pending.forEach(function (c) { byId[c.id] = norm(c); });
		return Object.keys(byId).map(function (k) { return byId[k]; })
			.sort(function (a, b) { return a.at < b.at ? -1 : a.at > b.at ? 1 : 0; });
	}

	// A reply joins the thread of its top comment. A reply whose parent has not
	// arrived yet (another region, not replicated) waits, hidden: shown as a
	// thread of its own it would be a pin-less phantom that points nowhere.
	function rebuildThreads() {
		var list = allComments(), roots = [], byId = {};
		list.forEach(function (c) { byId[c.id] = c; });
		function topOf(c) {
			for (var hops = 0; c && c.parent && hops < 20; hops++) c = byId[c.parent];
			return c && !c.parent ? c : null;
		}
		list.forEach(function (c) { if (!c.parent) roots.push({ root: c, replies: [] }); });
		var index = {};
		roots.forEach(function (t, i) { t.n = i + 1; index[t.root.id] = t; });
		list.forEach(function (c) {
			if (!c.parent) return;
			var top = topOf(c);
			if (top && index[top.id]) index[top.id].replies.push(c);
		});
		threads = roots;
	}
	// The last mark in a thread is its state.
	function isDone(t) {
		for (var i = t.replies.length - 1; i >= 0; i--) if (t.replies[i].mark) return t.replies[i].mark === 'done';
		return false;
	}
	function matches(t) { return filter === 'all' || isDone(t) === (filter === 'done'); }
	function openCount() { return threads.filter(function (t) { return !isDone(t); }).length; }
	// Pins of done threads stay hidden unless the filter shows them or the thread is open.
	function pinShown(t) { return !isDone(t) || (panelOpen && filter !== 'open') || t.root.id === openId; }
	function threadById(id) {
		for (var i = 0; i < threads.length; i++) if (threads[i].root.id === id) return threads[i];
		return null;
	}

	// ---------------------------------------------------------------- network
	function refresh() {
		lastFetch = Date.now();
		if (FILE) return Promise.resolve();
		return fetch(API + '?slug=' + encodeURIComponent(SLUG), { cache: 'no-store' })
			.then(function (r) { return r.ok ? r.json() : null; })
			.then(function (d) {
				if (!d || !Array.isArray(d.comments)) return setOffline(true);
				setOffline(false);
				var sig = JSON.stringify(d.comments);
				if (sig === lastSig && !Object.keys(mine).length) return; // nothing new: no re-render
				lastSig = sig;
				server = d.comments;
				var now = Date.now();
				Object.keys(mine).forEach(function (id) {   // the server has caught up, or 5 min passed
					if (server.some(function (c) { return c.id === id; }) ||
							now - Date.parse(mine[id].at) > 300000) delete mine[id];
				});
				Object.keys(gone).forEach(function (id) {   // the server has caught up with a delete, or 5 min passed
					if (!server.some(function (c) { return c.id === id; }) || now - gone[id] > 300000) delete gone[id];
				});
				changed();
			})
			.catch(function () { setOffline(true); });
	}
	function setOffline(v) {
		if (offline === v) return;
		offline = v;
		renderPanel();
	}

	function send(c) {
		if (c.parent && /^tmp-/.test(c.parent)) {   // its thread is not saved yet
			c.status = pending.some(function (p) { return p.id === c.parent; }) ? 'waiting' : 'failed';
			savePending();
			changed();
			return Promise.resolve();
		}
		c.status = 'sending';
		changed();
		var body = { slug: SLUG, parent: c.parent, name: c.name, text: c.text,
								 where: c.where, anchor: c.anchor, state: c.state };
		if (c.mark) body.mark = c.mark;
		if (c.suggest) body.suggest = c.suggest;
		return fetch(API, { method: 'POST', headers: { 'content-type': 'application/json' },
												body: JSON.stringify(body) })
			.then(function (r) {
				return r.json().catch(function () { return {}; }).then(function (d) {
					if (!r.ok || !d.comment) throw new Error(d.error || ('HTTP ' + r.status));
					if (d.key) { keys[d.comment.id] = d.key; saveKeys(); }
					return d.comment;
				});
			})
			.then(function (saved) {
				pending = pending.filter(function (p) { return p.id !== c.id; });
				savePending();
				mine[saved.id] = saved;
				if (openId === c.id) { openId = saved.id; if (bubbleFor === c.id) bubbleFor = saved.id; }
				if (pinNodes[c.id]) { pinNodes[saved.id] = pinNodes[c.id]; delete pinNodes[c.id]; }
				pending.forEach(function (p) {           // replies that waited for this thread
					if (p.parent === c.id) { p.parent = saved.id; send(p); }
				});
				savePending();
				changed();
			})
			.catch(function (err) {
				c.status = 'failed';
				c.error = String(err && err.message || err);
				savePending();
				changed();
			});
	}

	function queue(c) {
		if (FILE) return keep(c);
		c.id = 'tmp-' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
		c.at = new Date().toISOString();
		pending.push(c);
		savePending();
		send(c);
		return c.id;
	}

	// ---------------------------------------------------------------- file mode and export
	function record(c) {
		var clean = function (id) { return id && String(id).replace(/[^a-z0-9]/gi, '').toLowerCase().slice(0, 24); };
		var r = { id: clean(c.id), parent: clean(c.parent) || null, name: c.name, text: c.text, where: c.where || '',
							anchor: c.parent ? null : c.anchor, state: c.parent ? null : c.state || null, at: c.at };
		if (r.anchor && !r.anchor.quote) r.anchor = { sel: r.anchor.sel, text: r.anchor.text, tag: r.anchor.tag, fx: r.anchor.fx, fy: r.anchor.fy };
		if (c.mark) r.mark = c.mark;
		if (c.suggest) r.suggest = c.suggest;
		return r;
	}
	function dataBlock() {
		var node = document.getElementById('artifact-comments-data');
		try { var d = JSON.parse(node.textContent); return Array.isArray(d.comments) ? d.comments : []; } catch (e) { return []; }
	}
	// The comments saved inside the page, plus the ones written here.
	function loadFile() {
		var stored = loadJson(LOCAL_KEY, []), byId = {};
		if (!unsaved) { local = Array.isArray(stored) ? stored : []; removed = loadJson(GONE_KEY, {}); }
		dataBlock().concat(local).forEach(function (c) { if (c && c.id && !removed[c.id] && !removed[c.parent]) byId[c.id] = c; });
		server = Object.keys(byId).map(function (k) { return byId[k]; });
	}
	function storeFile() {
		try {
			localStorage.setItem(LOCAL_KEY, JSON.stringify(local));
			localStorage.setItem(GONE_KEY, JSON.stringify(removed));
		} catch (e) { unsaved = true; panelOpen = true; }
		loadFile();
		changed();
	}
	function keep(c) {
		c.id = (Date.now().toString(36) + Math.random().toString(36).slice(2, 8)).slice(0, 24);
		c.at = new Date().toISOString();
		local.push(record(c));
		keys[c.id] = 1;
		saveKeys();
		setTimeout(storeFile, 0);
		server.push(local[local.length - 1]);
		return c.id;
	}

	function payload() {
		return { format: 'artifact-comments', version: 1, slug: SLUG, title: document.title,
						 page: decodeURIComponent(location.pathname.split('/').pop() || 'index.html'),
						 exported: new Date().toISOString(), comments: allComments().map(record) };
	}
	function base64(text) {
		var bytes = new TextEncoder().encode(text), bin = '';
		for (var i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
		return btoa(bin);
	}
	// Text a person can read in a chat; the last line carries the data for `import`.
	function summary() {
		var out = [T('sumHead', SLUG) + ' (' + threads.length + ')'];
		threads.forEach(function (t) {
			var said = t.root.anchor.quote || t.root.anchor.text;
			out.push(t.n + '. ' + (t.root.where || '') + (said ? T('on') + '"' + said.slice(0, 80) + '"' : '') +
							 (isDone(t) ? ' [' + T('done') + ']' : ''));
			[t.root].concat(t.replies).forEach(function (c) {
				out.push('   ' + c.name + ': ' + c.text.replace(/\n/g, '\n     '));
				if (c.suggest) out.push('     ' + T('change') + ' "' + c.suggest.from + '" ' + T('to') + ' "' + c.suggest.to + '"');
			});
		});
		return out.join('\n') + '\n\nac-data:1:' + base64(JSON.stringify(payload())) + ':end\n';
	}
	function download(name, type, text) {
		var a = el('a');
		a.href = URL.createObjectURL(new Blob([text], { type: type }));
		a.download = name;
		a.hidden = true;
		root.querySelector('.layer').appendChild(a);
		a.click();
		setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
	}
	// A copy of this page with the comments inside.
	function pageCopy() {
		var doc = (snapshot || document.documentElement).cloneNode(true);
		Array.prototype.forEach.call(doc.querySelectorAll('artifact-comments,style[data-artifact-comments]'), function (n) { n.remove(); });
		if (doc.style.cursor === 'crosshair') doc.style.cursor = '';
		var data = doc.querySelector('#artifact-comments-data');
		if (!data) {
			data = document.createElement('script');
			data.type = 'application/json';
			data.id = 'artifact-comments-data';
			var client = doc.querySelector('script[data-artifact-comments-client],script[src*="artifact-comments"]');
			if (client) client.parentNode.insertBefore(data, client);
			else (doc.querySelector('body') || doc).appendChild(data);
		}
		data.textContent = JSON.stringify(payload()).replace(/</g, '\\u003c');
		var head = doc.querySelector('head');
		if (head && !head.querySelector('meta[charset]')) {
			var meta = document.createElement('meta');
			meta.setAttribute('charset', 'utf-8');
			head.insertBefore(meta, head.firstChild);
		}
		return '<!doctype html>\n' + doc.outerHTML + '\n';
	}
	function fileName(ext) {
		var base = payload().page.replace(/\.[a-z0-9]+$/i, '').replace(/(-comments)+$/, '') || SLUG;
		return base + '-comments.' + ext;
	}
	function shareBox() {
		var box = el('div', 'share');
		var status = el('div', 'share-status');
		status.setAttribute('role', 'status');
		box.appendChild(el('p', null, T(unsaved ? 'unsavedNote' : FILE ? 'fileNote' : 'offNote')));
		var row = el('div', 'share-actions');
		[['copyAll', function () {
			copyText(summary(), function (msg, show) {
				status.textContent = msg;
				if (show) { var ta = el('textarea', 'text'); ta.value = show; ta.rows = 4; status.appendChild(ta); ta.select(); }
			});
		}], ['saveFile', function () { download(fileName('html'), 'text/html;charset=utf-8', pageCopy()); }],
		 ['saveData', function () { download(fileName('json'), 'application/json', JSON.stringify(payload(), null, 1)); }]
		].forEach(function (a, i) {
			var b = el('button', i ? 'mark' : 'primary', T(a[0]));
			b.type = 'button';
			b.setAttribute('data-k', a[0]);
			b.onclick = a[1];
			row.appendChild(b);
		});
		box.appendChild(row);
		box.appendChild(status);
		return box;
	}

	// Delete a saved comment (a top comment takes its replies with it), or drop
	// an unsent one from this browser.
	function canDelete(c) { return !/^tmp-/.test(c.id) && !!(ownerKey || keys[c.id]); }
	function remove(c) {
		var t = !c.parent && threadById(c.id), n = t ? t.replies.length : 0;
		if (!window.confirm(T(n ? n === 1 ? 'delAsk1' : 'delAskN' : 'delAsk', n))) return;
		if (FILE) {
			removed[c.id] = 1;
			local = local.filter(function (r) { return r.id !== c.id && r.parent !== c.id; });
			if (openId === c.id) closeThread();
			storeFile();
			return;
		}
		var headers = { 'content-type': 'application/json' };
		if (ownerKey) headers.authorization = 'Bearer ' + ownerKey;
		fetch(API, { method: 'DELETE', headers: headers, body: JSON.stringify({ slug: SLUG, id: c.id, key: keys[c.id] || '' }) })
			.then(function (r) {
				return r.json().catch(function () { return {}; }).then(function (d) {
					if (!r.ok || !Array.isArray(d.deleted)) throw new Error(d.error || ('HTTP ' + r.status));
					return d.deleted;
				});
			})
			.then(function (ids) {
				var now = Date.now();
				ids.concat([c.id]).forEach(function (id) { gone[id] = now; delete mine[id]; delete keys[id]; });
				saveKeys();
				if (openId === c.id) closeThread();
				changed();
			})
			.catch(function (err) {
				renderBubble(T('notDeleted') + String(err && err.message || err));
			});
	}
	function discard(c) {
		if (!window.confirm(T('dropUnsent'))) return;
		pending = pending.filter(function (p) { return p.id !== c.id && p.parent !== c.id; });
		savePending();
		if (openId === c.id) closeThread();
		changed();
	}

	function retryFailed() {
		pending.forEach(function (c) { if (c.status !== 'sending') send(c); });
	}

	// ---------------------------------------------------------------- anchors
	function cssPath(el) {
		if (!(el instanceof Element)) return '';
		var parts = [];
		while (el && el.nodeType === 1 && el !== document.documentElement) {
			if (el.id && document.querySelectorAll('#' + cssEscape(el.id)).length === 1) {
				parts.unshift('#' + cssEscape(el.id));
				break;
			}
			var tag = el.tagName.toLowerCase();
			if (el === document.body) { parts.unshift('body'); break; }
			var parent = el.parentElement, seg = tag;
			if (parent) {
				var same = [];
				for (var i = 0; i < parent.children.length; i++)
					if (parent.children[i].tagName === el.tagName) same.push(parent.children[i]);
				if (same.length > 1) seg += ':nth-of-type(' + (same.indexOf(el) + 1) + ')';
			}
			parts.unshift(seg);
			el = parent;
		}
		return parts.join(' > ');
	}
	function cssEscape(s) {
		return window.CSS && CSS.escape ? CSS.escape(s) : String(s).replace(/[^a-zA-Z0-9_-]/g, '\\$&');
	}
	function snippet(el) {
		var t = (el.getAttribute && (el.getAttribute('aria-label') || el.getAttribute('alt'))) ||
						el.textContent || el.getAttribute && el.getAttribute('placeholder') || '';
		return String(t).replace(/\s+/g, ' ').trim().slice(0, 80);
	}
	function sameText(a, b) {
		a = (a || '').slice(0, 60); b = (b || '').slice(0, 60);
		return !!a && a === b;
	}

	// strict: the selector resolves and, if we stored text, the text still matches.
	// loose: the selector resolves (text may differ, e.g. the page switched language).
	function resolve(anchor, strict) {
		var el = null;
		if (anchor.sel) { try { el = document.querySelector(anchor.sel); } catch (e) { el = null; } }
		if (el && anchor.text && !sameText(snippet(el), anchor.text)) {
			if (strict) el = byText(anchor) || null;
		}
		if (!el && anchor.text) el = byText(anchor);
		return el;
	}
	function byText(anchor) {
		if (!anchor.tag) return null;
		var list;
		try { list = document.body.getElementsByTagName(anchor.tag); } catch (e) { return null; }
		for (var i = 0; i < list.length; i++) if (sameText(snippet(list[i]), anchor.text)) return list[i];
		return null;
	}

	// ---------------------------------------------------------------- selected words
	// All text of the page without white space, with the node and offset of every
	// character. White space differs between a selection and the source, so it is
	// left out on both sides. Built once per page change.
	var index = null;
	function textIndex() {
		if (index) return index;
		var str = [], nodes = [], offs = [], n;
		var walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
		while ((n = walk.nextNode())) {
			if (n.parentElement && n.parentElement.closest('script,style,noscript,template,textarea')) continue;
			var v = n.nodeValue;
			for (var i = 0; i < v.length; i++) if (!/\s/.test(v[i])) { str.push(v[i]); nodes.push(n); offs.push(i); }
		}
		index = { str: str.join(''), nodes: nodes, offs: offs, found: {} };
		return index;
	}
	function bare(s) { return String(s || '').replace(/\s+/g, ''); }
	// The quoted words as a Range, or null. Best match first: the words around the
	// quote, then the commented element, then the closest position.
	function findQuote(c) {
		var ix = textIndex(), a = c.anchor;
		if (ix.found[c.id] !== undefined) return ix.found[c.id];
		var q = bare(a.quote), pre = bare(a.pre), post = bare(a.post), el = null, best = -1, top = -1e9, count = 0, ctxBest = 0, inBest = false;
		try { el = a.sel ? document.querySelector(a.sel) : null; } catch (e) {}
		var want = -1;
		if (el && typeof a.at === 'number') {
			for (var k = 0; k < ix.nodes.length; k++) if (el.contains(ix.nodes[k])) { want = k + bare(el.textContent.slice(0, a.at)).length; break; }
		}
		for (var i = q ? ix.str.indexOf(q) : -1; i !== -1 && count < 500; i = ix.str.indexOf(q, i + 1)) {
			count++;
			var m = 0, p = 0;
			while (m < pre.length && ix.str[i - 1 - m] === pre[pre.length - 1 - m]) m++;
			while (p < post.length && ix.str[i + q.length + p] === post[p]) p++;
			var inside = !!el && el.contains(ix.nodes[i]);
			var score = (m + p) * 2 + (inside ? 1 : 0) - (want >= 0 ? Math.abs(i - want) / 1e7 : 0);
			if (score > top) { top = score; best = i; ctxBest = m + p; inBest = inside; }
		}
		// a short or repeated word far from its old home, with nothing around it matching, is not the same place
		if (best >= 0 && !inBest && ctxBest < Math.min(6, pre.length + post.length) && (count > 1 || q.length < 8)) best = -1;
		var range = null;
		if (best >= 0) {
			range = document.createRange();
			range.setStart(ix.nodes[best], ix.offs[best]);
			range.setEnd(ix.nodes[best + q.length - 1], ix.offs[best + q.length - 1] + 1);
		}
		return (ix.found[c.id] = range);
	}
	// Where a comment is now: its element, the quoted words, and whether the
	// original place is gone.
	function place(c) {
		if (onItsState(c) === false) return { el: null, range: null, moved: false };
		if (!c.anchor.quote) return { el: anchorEl(c), range: null, moved: !c.state && !resolve(c.anchor, true) };
		var range = findQuote(c);
		if (range) return { el: range.startContainer.parentElement, range: range, moved: false };
		return { el: resolve(c.anchor, true) || resolve(c.anchor, false), range: null, moved: true };
	}
	var highlightCss = false;
	function paint(plain, on) {
		if (!window.CSS || !CSS.highlights || !window.Highlight) return;
		if (!highlightCss && (plain.length || on.length)) {
			highlightCss = true;
			// text colour set too, so the words stay readable on a dark page
			var rules = '::highlight(artifact-comments){background-color:#ffedb0;color:#1f2328}::highlight(artifact-comments-on){background-color:#ffd45c;color:#1f2328}';
			try {
				var sheet = new CSSStyleSheet();
				sheet.replaceSync(rules);
				document.adoptedStyleSheets = Array.prototype.concat.call([], Array.from(document.adoptedStyleSheets), sheet);
			} catch (e) {
				var st = el('style', null, rules);
				st.setAttribute('data-artifact-comments', '');
				document.head.appendChild(st);
			}
		}
		[['artifact-comments', plain], ['artifact-comments-on', on]].forEach(function (p) {
			if (!p[1].length) return CSS.highlights.delete(p[0]);
			var h = new Highlight();
			p[1].forEach(function (r) { h.add(r); });
			CSS.highlights.set(p[0], h);
		});
	}

	// The selection, when it is words of the page (not of a field or of our UI).
	function pageSelection() {
		var s = window.getSelection && window.getSelection();
		if (!s || !s.rangeCount || s.isCollapsed) return null;
		var range = s.getRangeAt(0), node = range.commonAncestorContainer;
		var owner = node.nodeType === 1 ? node : node.parentElement;
		if (!owner || !document.body.contains(owner) || owner.closest('input,textarea,select,[contenteditable]:not([contenteditable="false"])')) return null;
		var text = s.toString().replace(/\s+/g, ' ').trim();
		var rects = range.getClientRects();
		if (!text || !rects.length) return null;
		return { el: owner, range: range.cloneRange(), text: text, rect: rects[rects.length - 1] };
	}
	function quoteAnchor(anchor, pick) {
		anchor.quote = pick.text.slice(0, 200);
		var before = document.createRange();
		before.selectNodeContents(pick.el);
		before.setEnd(pick.range.startContainer, pick.range.startOffset);
		anchor.at = before.toString().length;
		var ix = textIndex(), lo = 0, hi = ix.nodes.length;
		while (lo < hi) {                      // first character inside the selection
			var mid = (lo + hi) >> 1;
			if (pick.range.comparePoint(ix.nodes[mid], ix.offs[mid]) < 0) lo = mid + 1; else hi = mid;
		}
		var end = lo + bare(anchor.quote).length;
		anchor.pre = ix.str.slice(Math.max(0, lo - 24), lo);
		anchor.post = ix.str.slice(end, end + 24);
	}
	var picked = null;
	function offerSelection() {
		picked = picking || composer ? null : pageSelection();
		selBtn.hidden = !picked;
		if (!picked) return;
		var r = picked.rect;
		selBtn.style.left = Math.max(8, Math.min(innerWidth - selBtn.offsetWidth - 8, r.right - selBtn.offsetWidth / 2)) + 'px';
		selBtn.style.top = Math.max(8, Math.min(innerHeight - selBtn.offsetHeight - 70, r.bottom + 8)) + 'px';
	}
	function commentOnSelection() {
		var p = picked || pageSelection();
		if (!p) return false;
		selBtn.hidden = true;
		picked = null;
		closeThread();
		pausePage();
		openComposer(p.el, p.rect.right, p.rect.top + p.rect.height / 2, p);
		return true;
	}

	// The on-screen point of an anchor, or null when the part is not visible:
	// not rendered, scrolled out of its scroll box, or outside the viewport.
	// Is the page showing the state this comment was left in? true, false, or
	// undefined when the page has no isCurrent() and cannot tell. Pages that
	// reuse the same elements for different content (a walkthrough redrawing
	// one phone screen after another) need it, or a pin would sit on every
	// screen's version of the element.
	function onItsState(c) {
		try { return A().isCurrent && c.state ? A().isCurrent(c.state) : undefined; } catch (e) { return undefined; }
	}
	// The element a pin sits on right now, or null. The text must still match,
	// unless the page confirms it is the comment's own state (the same screen in
	// another language, a field still being typed).
	function anchorEl(c) {
		var cur = onItsState(c);
		if (cur === false) return null;
		var e = resolve(c.anchor, true);
		if (!e && cur === true) e = resolve(c.anchor, false);
		return e;
	}

	function pointOf(anchor, el, range) {
		if (!el || !el.getBoundingClientRect) return null;
		var r = el.getBoundingClientRect();
		if (r.width === 0 && r.height === 0) return null;
		var x = r.left + anchor.fx * r.width, y = r.top + anchor.fy * r.height;
		if (range) {                 // on quoted words: the pin sits at the end of the first line
			var line = range.getClientRects()[0];
			if (!line) return null;
			x = line.right; y = line.top + 4;
		}
		for (var p = el.parentElement; p && p !== document.documentElement; p = p.parentElement) {
			var cs = styleOf(p);
			if (cs.display === 'none' || cs.visibility === 'hidden') return null;
			if (/(auto|scroll|hidden|clip)/.test(cs.overflow + cs.overflowX + cs.overflowY)) {
				var pr = p.getBoundingClientRect();
				if (x < pr.left - 1 || x > pr.right + 1 || y < pr.top - 1 || y > pr.bottom + 1) return null;
			}
		}
		var own = styleOf(el);
		if (own.visibility === 'hidden' || own.display === 'none') return null;
		if (x < 0 || y < 0 || x > innerWidth || y > innerHeight) return null;
		return { x: x, y: y, rect: r };
	}

	// Nearest heading above the element, as a readable "where" for plain pages.
	function headingFor(el) {
		var hs = document.querySelectorAll('h1,h2,h3,h4'), best = null;
		for (var i = 0; i < hs.length; i++) {
			var pos = hs[i].compareDocumentPosition(el);
			if (hs[i] === el || hs[i].contains(el) || (pos & Node.DOCUMENT_POSITION_FOLLOWING)) best = hs[i];
		}
		return best ? snippet(best) : '';
	}
	function whereFor(el) {
		var label = '';
		try { label = A().label ? A().label(el) : ''; } catch (e) {}
		return String(label || headingFor(el) || document.title || '').slice(0, 200);
	}
	function stateNow() {
		var s = null;
		try { s = A().state ? A().state() : null; } catch (e) {}
		if (!s && location.hash && !LINK.test(location.hash)) s = { hash: location.hash };
		return s;
	}
	function pausePage() { try { if (A().pause) A().pause(); } catch (e) {} }

	// ---------------------------------------------------------------- DOM
	var host = document.createElement('artifact-comments');
	host.setAttribute('data-artifact-comments', '');
	var root = host.attachShadow({ mode: 'open' });
	root.innerHTML = '<style>' + CSS_TEXT() + '</style>' +
		'<div class="layer" part="layer">' +
		'  <div class="pins"></div>' +
		'  <div class="catchers"></div>' +
		'  <div class="hover"></div>' +
		'  <div class="flash"></div>' +
		'  <aside class="panel" hidden></aside>' +
		'  <div class="fab ' + (POSITION === 'left' ? 'left' : 'right') + '">' +
		'    <button class="fab-list" type="button">' + ICON_CHAT + '<span></span><b class="count">0</b></button>' +
		'    <button class="fab-add" type="button">' + ICON_PLUS + '<span></span></button>' +
		'  </div>' +
		'  <div class="banner" role="status" hidden><span></span>' +
		'    <button class="banner-x" type="button"></button><span class="kbd">Esc</span></div>' +
		'  <div class="bubble" hidden></div>' +
		'  <div class="compose" hidden></div>' +
		'  <div class="peek" hidden></div>' +
		'  <button class="selbtn primary" type="button" hidden></button>' +
		'</div>';
	var $ = function (s) { return root.querySelector(s); };
	var pinsEl = $('.pins'), hoverBox = $('.hover'), flashBox = $('.flash'), banner = $('.banner'),
			bubble = $('.bubble'), compose = $('.compose'), panel = $('.panel'), peek = $('.peek'),
			catchers = $('.catchers'), countEl = $('.count'), addBtn = $('.fab-add'), selBtn = $('.selbtn');

	$('.fab-list span').textContent = T('comments');
	$('.fab-add span').textContent = T('comment');
	$('.banner span').textContent = T('pick');
	$('.banner-x').textContent = T('cancel');
	$('.fab-list').title = T('allComments');
	$('.fab-add').title = T('addTitle') + ' (C)';

	function mount() {
		if (!document.documentElement.contains(host)) document.documentElement.appendChild(host);
	}

	// ---------------------------------------------------------------- render
	function changed() {
		rebuildThreads();
		if (index) index.found = {};
		countEl.textContent = openCount();
		countEl.title = T('openCount', openCount());
		if (openId && !threadById(openId)) openId = null;
		renderPanel();
		renderBubble();
		schedule();
		if (linkId) setTimeout(followLink, 0);
	}
	// Open the thread a link points at, once its comment has arrived.
	function followLink() {
		var t = linkId && threads.filter(function (t) {
			return t.root.id === linkId || t.replies.some(function (r) { return r.id === linkId; });
		})[0];
		if (!t) return;
		linkId = null;
		if (!matches(t)) filter = 'all';
		panelOpen = true;
		openThread(t.root.id, true);
	}

	// Copy text. Where the browser refuses, show it selected so it can be copied by hand.
	function copyText(text, note) {
		var by = function () {
			var ta = el('textarea', 'text copybox');
			ta.value = text;
			root.querySelector('.layer').appendChild(ta);
			ta.select();
			var ok = false;
			try { ok = document.execCommand('copy'); } catch (e) {}
			ta.remove();
			return ok;
		};
		var done = function () { note(T('copied')); };
		var fail = function () { if (by()) done(); else note(T('copyFail'), text); };
		if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, fail);
		else fail();
	}

	function el(tag, cls, text) {
		var e = document.createElement(tag);
		if (cls) e.className = cls;
		if (text != null) e.textContent = text;
		return e;
	}
	function ago(iso) {
		var s = (Date.now() - Date.parse(iso)) / 1000;
		if (!isFinite(s)) return '';
		if (s < 45) return T('justNow');
		if (s < 3600) return T('mAgo', Math.round(s / 60));
		if (s < 86400) return T('hAgo', Math.round(s / 3600));
		if (s < 604800) return T('dAgo', Math.round(s / 86400));
		return new Date(iso).toLocaleDateString(LANG, { day: 'numeric', month: 'short', year: 'numeric' });
	}
	function count(n) { return T(n === 1 ? 'reply1' : 'replyN', n); }
	function button(cls, text, run) {
		var b = el('button', cls, text);
		b.type = 'button';
		if (run) b.onclick = run;
		return b;
	}
	function statusLine(c) {
		if (c.status === 'sending') return el('div', 'status', T('sending'));
		if (c.status === 'waiting') return el('div', 'status', T('waiting'));
		if (c.status !== 'failed') return null;
		var s = el('div', 'status failed', T('notSent'));
		s.appendChild(button('link', T('retry'), function (e) { e.stopPropagation(); send(c); }));
		s.appendChild(document.createTextNode(' · '));
		s.appendChild(button('link', T('discard'), function (e) { e.stopPropagation(); discard(c); }));
		return s;
	}
	// "Mira Halim" -> "MH"
	function initials(name) {
		var w = String(name || '').trim().split(/\s+/);
		var first = function (s) { return Array.from(s || '')[0] || ''; };
		return (first(w[0]) + (w.length > 1 ? first(w[w.length - 1]) : '')).toUpperCase() || '?';
	}
	function messageNode(c) {
		var m = el('div', 'msg');
		var h = el('div', 'msg-head');
		h.appendChild(el('span', 'avatar', initials(c.name)));
		h.appendChild(el('b', 'who', c.name));
		h.appendChild(el('span', 'when', ago(c.at)));
		if (canDelete(c)) {
			var del = button('del', T('del'), function (e) { e.stopPropagation(); remove(c); });
			del.title = T(ownerKey && !keys[c.id] ? 'delOwner' : 'delOwn');
			h.appendChild(del);
		}
		m.appendChild(h);
		var t = el('div', 'txt', c.text);
		t.dir = 'auto';
		m.appendChild(t);
		if (c.suggest) m.appendChild(suggestNode(c.suggest));
		var st = statusLine(c);
		if (st) m.appendChild(st);
		return m;
	}

	function filterBar() {
		var bar = el('div', 'filters');
		bar.setAttribute('role', 'group');
		var open = openCount();
		[['open', open], ['done', threads.length - open], ['all', threads.length]].forEach(function (f) {
			var b = el('button', 'filter', T(f[0]) + ' ' + f[1]);
			b.type = 'button';
			b.setAttribute('data-f', f[0]);
			b.setAttribute('data-k', 'f-' + f[0]);
			b.setAttribute('aria-pressed', String(filter === f[0]));
			b.onclick = function () { filter = f[0]; renderPanel(); schedule(); };
			bar.appendChild(b);
		});
		return bar;
	}

	// Mark a thread done or open again: an ordinary reply with one more field.
	function mark(value) {
		var f = bubble.querySelector('form.reply'), ta = f.querySelector('textarea');
		var name = f._name.value.trim();
		if (!name) { askName(f); renderBubble(T('nameFirst')); return; }
		setName(name);
		var said = ta.value.trim(), label = T(value === 'done' ? 'doneText' : 'reopenText');
		queue({ parent: openId, name: name, mark: value, text: (said ? label + ': ' + said : label).slice(0, 1000) });
		ta.value = '';
		syncNameFields();
		renderBubble('');
	}
	function askName(f) {
		f._name.hidden = false;
		f.querySelector('.as').hidden = true;
		f._name.focus();
	}

	function closeButton(label, run) {
		var x = button('x', '×', run);
		x.title = label;
		x.setAttribute('aria-label', label);
		return x;
	}

	function suggestNode(s) {
		var d = el('div', 'sug');
		d.dir = 'auto';
		d.appendChild(el('del', null, s.from));
		d.appendChild(document.createTextNode(' → '));
		d.appendChild(el('ins', null, s.to || T('remove')));
		return d;
	}

	// ---------------------------------------------------------------- focus
	function focusOn(n) { try { if (n) n.focus({ preventScroll: true }); } catch (e) {} }
	function inside(box) { var a = root.activeElement; return !!a && box.contains(a); }
	function focused() { return root.activeElement || document.activeElement; }
	// Back to what opened a dialog. A panel row is rebuilt, so it is found again by its data-k.
	function focusBack(from, other) {
		var k = from && from.getAttribute && from.getAttribute('data-k');
		if (k) from = panel.querySelector('[data-k="' + k + '"]');
		var ok = from && from !== document.body && from.isConnected && from.getClientRects().length;
		focusOn(ok ? from : other);
	}
	function asDialog(box, label) {
		box.setAttribute('role', 'dialog');
		box.setAttribute('aria-label', label);
		box.tabIndex = -1;
	}
	function closePanel() {
		var was = inside(panel);
		panelOpen = false;
		renderPanel();
		if (was) focusOn(root.querySelector('.fab-list'));
	}

	function renderPanel() {
		panel.hidden = !panelOpen;
		root.querySelector('.fab-list').setAttribute('aria-expanded', String(panelOpen));
		schedule();
		if (!panelOpen) return;
		asDialog(panel, T('comments'));
		var had = inside(panel) && root.activeElement.getAttribute('data-k');
		var oldRows = panel.querySelector('.rows'), keep = oldRows ? oldRows.scrollTop : 0;
		panel.textContent = '';
		var head = el('div', 'panel-head');
		head.appendChild(el('b', null, T('comments') + ' (' + threads.length + ')'));
		var tools = el('div', 'panel-tools');
		var eye = button('link', T(pinsHidden ? 'showPins' : 'hidePins'), function () {
			pinsHidden = !pinsHidden;
			try { localStorage.setItem(PINS_KEY, pinsHidden ? '1' : '0'); } catch (e) {}
			renderPanel(); schedule();
		});
		eye.setAttribute('data-k', 'eye');
		var x = closeButton(T('close'), closePanel);
		x.setAttribute('data-k', 'px');
		tools.appendChild(eye); tools.appendChild(x);
		head.appendChild(tools);
		panel.appendChild(head);
		if (FILE || offline || unsaved) panel.appendChild(shareBox());
		if (threads.length) panel.appendChild(filterBar());
		if (!threads.length) {
			panel.appendChild(el('p', 'empty', T('empty')));
			panel.appendChild(panelFoot());
			if (had) focusOn(panel);
			return;
		}
		var list = el('div', 'rows');
		var shown = threads.filter(matches);
		if (!shown.length) list.appendChild(el('p', 'empty', T(filter === 'done' ? 'noneDone' : 'noneOpen')));
		shown.forEach(function (t) {
			var row = el('button', 'row' + (t.root.id === openId ? ' on' : '') + (isDone(t) ? ' is-done' : ''));
			row.setAttribute('data-k', 'row-' + t.root.id);
			row.type = 'button';
			var top = el('div', 'row-head');
			top.appendChild(el('span', 'num', String(t.n)));
			top.appendChild(el('b', 'who', t.root.name));
			top.appendChild(el('span', 'when', ago(t.root.at)));
			row.appendChild(top);
			if (t.root.where) row.appendChild(el('div', 'where', t.root.where));
			var tx = el('div', 'txt clamp', t.root.text);
			tx.dir = 'auto';
			row.appendChild(tx);
			if (t.root.suggest) row.appendChild(suggestNode(t.root.suggest));
			var foot = [];
			if (place(t.root).moved) foot.push(T('placeChanged'));
			if (isDone(t)) foot.push('✓ ' + T('done'));
			if (t.replies.length) foot.push(count(t.replies.length));
			if (t.root.status === 'failed' || t.replies.some(function (r) { return r.status === 'failed'; }))
				foot.push(T('unsent'));
			if (foot.length) row.appendChild(el('div', 'meta', foot.join(' · ')));
			row.onclick = function () { openThread(t.root.id, true); };
			list.appendChild(row);
		});
		panel.appendChild(list);
		panel.appendChild(panelFoot());
		list.scrollTop = keep;
		var on = list.querySelector('.row.on');   // bring the open thread into the list's view,
		if (on) {                                 // without scrolling the page itself
			if (on.offsetTop < list.scrollTop) list.scrollTop = on.offsetTop - 4;
			else if (on.offsetTop + on.offsetHeight > list.scrollTop + list.clientHeight)
				list.scrollTop = on.offsetTop + on.offsetHeight - list.clientHeight + 4;
		}
		if (had) focusOn(panel.querySelector('[data-k="' + had + '"]') || panel);
	}

	// Version line under the list, with a link to what changed.
	function panelFoot() {
		var f = el('div', 'panel-foot');
		f.appendChild(el('span', 'ver', 'artifact-comments v' + VERSION));
		f.appendChild(document.createTextNode(' · '));
		var a = el('a', 'foot-link', T('whatsNew'));
		a.href = CHANGELOG;
		a.target = '_blank';
		a.rel = 'noopener noreferrer';
		f.appendChild(a);
		if (ownerKey) {
			f.appendChild(document.createTextNode(' · ' + T('ownerMode') + ' '));
			f.appendChild(button('link', T('exit'), function () {
				ownerKey = '';
				try { localStorage.removeItem(OWNER_KEY); } catch (e) {}
				changed();
			}));
		}
		return f;
	}

	// The bubble is built once per opened thread; a refresh only swaps the
	// message list, so a half-typed reply survives it.
	var bubbleFor = null;
	function renderBubble(note) {
		var t = openId && threadById(openId);
		if (!t) { bubble.hidden = true; bubbleFor = null; return; }
		if (bubbleFor !== openId) {
			bubbleFor = openId;
			bubble.textContent = '';
			var head = el('div', 'bubble-head');
			head.appendChild(el('span', 'num'));
			head.appendChild(el('span', 'where'));
			head.appendChild(closeButton(T('closeEsc'), closeThread));
			bubble.appendChild(head);
			var nt = el('div', 'note');
			nt.hidden = true;
			bubble.appendChild(nt);
			bubble.appendChild(el('div', 'quote'));
			bubble.appendChild(el('div', 'msgs'));
			var ta0 = el('div', 'thread-tools');
			var mk = el('button', 'mark');
			mk.type = 'button';
			mk.onclick = function () { mark(mk.getAttribute('data-mark')); };
			var link = el('button', 'link copy-link', T('copyLink'));
			link.type = 'button';
			link.onclick = function () {
				var url = location.href.split('#')[0] + '#ac-' + openId;
				copyText(url, function (msg, show) { renderBubble(show ? msg + ' ' + show : msg); });
			};
			ta0.appendChild(link);
			ta0.appendChild(mk);
			bubble.appendChild(ta0);
			bubble.appendChild(replyForm());
		}
		bubble.querySelector('.num').textContent = String(t.n);
		bubble.querySelector('.where').textContent = t.root.where || '';
		var q = bubble.querySelector('.quote');
		var said = t.root.anchor.quote || t.root.anchor.text;
		q.textContent = said ? '“' + said + '”' : '';
		q.hidden = !said;
		q.dir = 'auto';
		var n = bubble.querySelector('.note');
		if (note !== undefined) { n.textContent = note || ''; n.hidden = !note; }
		var msgs = bubble.querySelector('.msgs');
		var held = inside(msgs);
		var atBottom = msgs.scrollHeight - msgs.scrollTop - msgs.clientHeight < 8, keepTop = msgs.scrollTop;
		msgs.textContent = '';
		msgs.appendChild(messageNode(t.root));
		t.replies.forEach(function (r) { msgs.appendChild(messageNode(r)); });
		msgs.scrollTop = atBottom ? msgs.scrollHeight : keepTop;
		var done = isDone(t), mb = bubble.querySelector('.mark');
		mb.textContent = T(done ? 'reopen' : 'markDone');
		mb.setAttribute('data-mark', done ? 'open' : 'done');
		mb.disabled = /^tmp-/.test(t.root.id);
		asDialog(bubble, T('thread', t.n));
		bubble.hidden = false;
		if (held) focusOn(bubble);
		if (!bubble._placed) drawPins();   // placed before the first frame shows it
	}

	function nameField(form) {
		var saved = getName();
		var wrap = el('div', 'name-wrap');
		var input = el('input', 'name');
		input.placeholder = T('yourName');
		input.setAttribute('aria-label', T('yourName'));
		input.maxLength = 60;
		input.value = saved;
		input.autocomplete = 'name';
		var as = el('div', 'as');
		as.appendChild(document.createTextNode(T('as') + ' '));
		var who = el('b', null, saved);
		as.appendChild(who);
		var change = button('link', T('changeName'), function () { as.hidden = true; input.hidden = false; input.focus(); input.select(); });
		as.appendChild(document.createTextNode(' · '));
		as.appendChild(change);
		input.hidden = !!saved;
		as.hidden = !saved;
		wrap.appendChild(as);
		wrap.appendChild(input);
		form._name = input;
		return wrap;
	}

	function replyForm() {
		var f = el('form', 'form reply');
		f.appendChild(nameField(f));
		var ta = el('textarea', 'text');
		ta.rows = 2; ta.maxLength = 1000; ta.placeholder = T('reply'); ta.dir = 'auto';
		ta.setAttribute('aria-label', T('reply'));
		f.appendChild(ta);
		var row = el('div', 'actions');
		row.appendChild(el('span', 'hint', T('replyHint')));
		var go = el('button', 'primary', T('reply'));
		go.type = 'submit';
		row.appendChild(go);
		f.appendChild(row);
		f.onsubmit = function (e) {
			e.preventDefault();
			var name = f._name.value.trim(), text = ta.value.trim();
			if (!name) { askName(f); return; }
			if (!text) { ta.focus(); return; }
			setName(name);
			queue({ parent: openId, name: name, text: text });
			ta.value = '';
			syncNameFields();
		};
		return f;
	}
	function syncNameFields() {
		var saved = getName();
		root.querySelectorAll('.name-wrap').forEach(function (w) {
			var input = w.querySelector('input.name'), as = w.querySelector('.as');
			if (!saved) return;
			if (document.activeElement === host && root.activeElement === input) return;
			input.value = saved;
			as.querySelector('b').textContent = saved;
			input.hidden = true; as.hidden = false;
		});
	}

	var composerFrom = null, threadFrom = null;
	function openComposer(target, x, y, pick) {
		composerFrom = focused();
		var r = target.getBoundingClientRect();
		composer = {
			anchor: {
				sel: cssPath(target), text: snippet(target), tag: target.tagName.toLowerCase(),
				fx: r.width ? Math.min(1, Math.max(0, (x - r.left) / r.width)) : 0.5,
				fy: r.height ? Math.min(1, Math.max(0, (y - r.top) / r.height)) : 0.5
			},
			where: whereFor(target), state: stateNow(), el: target
		};
		if (pick) quoteAnchor(composer.anchor, pick);
		compose.textContent = '';
		var f = el('form', 'form');
		var head = el('div', 'bubble-head');
		head.appendChild(el('b', null, T('newComment')));
		head.appendChild(closeButton(T('cancelEsc'), closeComposer));
		f.appendChild(head);
		if (composer.where) f.appendChild(el('div', 'where', composer.where));
		if (pick) f.appendChild(el('div', 'quote', '“' + composer.anchor.quote + '”'));
		f.appendChild(nameField(f));
		var ta = el('textarea', 'text');
		ta.rows = 3; ta.maxLength = 1000; ta.placeholder = T('write'); ta.dir = 'auto';
		ta.setAttribute('aria-label', T('write'));
		f.appendChild(ta);
		var sw = null, to = null;
		if (pick && pick.text.length <= 500) {
			var label = el('label', 'switch');
			sw = el('input');
			sw.type = 'checkbox';
			label.appendChild(sw);
			label.appendChild(document.createTextNode(' ' + T('suggestSwitch')));
			to = el('textarea', 'text suggest-to');
			to.rows = 2; to.maxLength = 500; to.value = to.defaultValue = pick.text; to.hidden = true; to.dir = 'auto';
			to.setAttribute('aria-label', T('newText'));
			sw.onchange = function () { to.hidden = !sw.checked; if (sw.checked) { to.focus(); to.select(); } };
			f.appendChild(label);
			f.appendChild(to);
		}
		var row = el('div', 'actions');
		row.appendChild(el('span', 'hint', T('postHint')));
		var go = el('button', 'primary', T('post'));
		go.type = 'submit';
		row.appendChild(go);
		f.appendChild(row);
		f.onsubmit = function (e) {
			e.preventDefault();
			var name = f._name.value.trim(), text = ta.value.trim();
			if (!name) { askName(f); return; }
			var change = sw && sw.checked && to.value.trim() !== pick.text ? { from: pick.text, to: to.value.trim() } : null;
			if (!text && !change) { (sw && sw.checked ? to : ta).focus(); return; }
			setName(name);
			var c = composer;
			var id = queue({ parent: null, name: name, text: text || T('suggestText'), where: c.where,
											 anchor: c.anchor, state: c.state, suggest: change });
			var sel = window.getSelection && window.getSelection();
			if (pick && sel) sel.removeAllRanges();
			closeComposer();
			setPicking(false);
			openId = id;
			bubble._placed = false;
			changed();
			renderBubble('');
		};
		compose.appendChild(f);
		asDialog(compose, T('newComment'));
		compose.hidden = false;
		placeNear(compose, x, y);
		(f._name.hidden ? ta : f._name).focus();
		hoverBox.style.display = 'none';
	}
	function closeComposer() {
		var was = inside(compose);
		composer = null;
		compose.hidden = true;
		compose.textContent = '';
		if (was) focusBack(composerFrom, addBtn);
	}
	function replyDirty() {
		var ta = bubble.querySelector('textarea');
		return !!(ta && ta.value.trim());
	}
	function composerDirty() {
		if (!composer) return false;
		var ta = compose.querySelector('textarea'), nm = compose.querySelector('input.name');
		var to = compose.querySelector('.suggest-to');
		return !!((ta && ta.value.trim()) || (to && !to.hidden && to.value !== to.defaultValue) ||
							(nm && !nm.hidden && nm.value.trim() && nm.value.trim() !== getName()));
	}

	// Beside (x, y), inside the viewport, and never over the Comment buttons:
	// a box that reaches their strip at the bottom stops above it.
	function placeNear(box, x, y) {
		var w = box.offsetWidth || 300, h = box.offsetHeight || 200, m = 8;
		var lo = m, hi = innerWidth - m, side = panel.hidden ? null : panel.getBoundingClientRect();
		if (side && hi - side.width - 34 >= w) {   // room for both: keep clear of the open list
			if (POSITION === 'left') lo = side.right + m; else hi = side.left - m;
		}
		var left = x + 16 + w < hi ? x + 16 : x - 36 - w;   // flipped: clear of the pin too
		left = Math.max(lo, Math.min(left, hi - w));
		var fab = root.querySelector('.fab').getBoundingClientRect();
		var overFab = left < fab.right + m && left + w > fab.left - m;
		var floor = overFab ? fab.top - m : innerHeight - m, top = y - 24;
		if (left < x) {                    // it would cover the words before the pin: under their line, or above it
			if (y + 56 + h <= floor) top = y + 56;
			else if (y - 12 - h >= m) top = y - 12 - h;
		}
		top = Math.max(m, Math.min(top, floor - h));
		box.style.left = left + 'px';
		box.style.top = top + 'px';
	}

	// ---------------------------------------------------------------- pins
	// Redraw on the next frame, and keep redrawing for `ms` to follow page
	// animations. `lazy` is for page mutations: an autoplaying walkthrough types
	// text every 45 ms, and pins only need about 30 redraws a second for that.
	// Scrolling and our own actions redraw on every frame, so pins never lag.
	var raf = 0, busyUntil = 0, smoothUntil = 0, lastDraw = 0, owed = false;
	function schedule(ms, lazy) {
		var until = Date.now() + (ms || 0);
		busyUntil = Math.max(busyUntil, until);
		if (!lazy) smoothUntil = Math.max(smoothUntil, until + 50);
		if (!raf) raf = requestAnimationFrame(frame);
	}
	function frame() {
		raf = 0;
		var now = Date.now();
		if (now <= smoothUntil || now - lastDraw >= 32) { lastDraw = now; owed = false; drawPins(); }
		else owed = true;
		if (now < busyUntil || owed) raf = requestAnimationFrame(frame);
	}

	// One getComputedStyle per element per redraw, shared by every pin.
	var styleCache = null;
	function styleOf(n) {
		if (!styleCache) return getComputedStyle(n);
		var s = styleCache.get(n);
		if (!s) { s = getComputedStyle(n); styleCache.set(n, s); }
		return s;
	}

	var pinNodes = {};
	function drawPins() {
		styleCache = new Map();
		try { drawPinsNow(); } finally { styleCache = null; }
	}
	function drawPinsNow() {
		var seen = {}, plain = [], lit = [];
		threads.forEach(function (t) {
			var id = t.root.id, at = pinsHidden || !pinShown(t) ? null : place(t.root);
			if (at && at.range) (id === openId ? lit : plain).push(at.range);
			var p = at && pointOf(t.root.anchor, at.el, at.range);
			var node = pinNodes[id];
			if (!p) { if (node) node.style.display = 'none'; return; }
			if (!node) {
				node = pinNodes[id] = el('button', 'pin');
				node.type = 'button';
				node.onclick = function (e) { e.stopPropagation(); openThread(node._id, false); };
				node.onmouseenter = function () { showPeek(node._id, node); };
				node.onmouseleave = function () { peek.hidden = true; };
				pinsEl.appendChild(node);
			}
			node._id = id;   // read at click time: a pin outlives the temporary id of an unsaved comment
			node.textContent = String(t.n);
			node.setAttribute('aria-label', T('pinLabel', t.n));
			node.setAttribute('data-n', String(t.n));
			node.classList.toggle('on', id === openId);
			node.classList.toggle('failed', t.root.status === 'failed');
			node.classList.toggle('is-done', isDone(t));
			node.style.display = '';
			node.style.left = Math.round(p.x) + 'px';
			node.style.top = Math.round(p.y) + 'px';
			seen[id] = true;
		});
		paint(plain, lit);
		Object.keys(pinNodes).forEach(function (id) {
			if (!seen[id] && !threadById(id)) { pinNodes[id].remove(); delete pinNodes[id]; }
		});
		// keep the bubble beside its pin while the page scrolls or animates
		if (openId && !bubble.hidden) {
			var n = pinNodes[openId];
			if (n && n.style.display !== 'none') {
				var r = n.getBoundingClientRect();
				placeNear(bubble, r.right, r.top + 4);
			} else if (!bubble._placed) {
				bubble.style.left = Math.max(8, (innerWidth - bubble.offsetWidth) / 2) + 'px';
				bubble.style.top = '72px';
			}
			bubble._placed = true;
		}
		if (composer && !compose.hidden) {
			var cp = composer.el && composer.el.isConnected ? pointOf(composer.anchor, composer.el) : null;
			if (cp) placeNear(compose, cp.x, cp.y);
		}
		if (flashEl && Date.now() < flashUntil && flashEl.isConnected) {
			var fr = flashEl.getBoundingClientRect();
			setBox(flashBox, fr, 4);
			flashBox.style.display = 'block';
		} else { flashBox.style.display = 'none'; flashEl = null; }
		if (picking) drawCatchers();
	}
	function setBox(box, r, pad) {
		box.style.left = (r.left - pad) + 'px';
		box.style.top = (r.top - pad) + 'px';
		box.style.width = (r.width + pad * 2) + 'px';
		box.style.height = (r.height + pad * 2) + 'px';
	}
	function showPeek(id, node) {
		var t = threadById(id);
		if (!t || id === openId) return;
		peek.textContent = '';
		peek.appendChild(el('b', null, t.root.name));
		var tx = el('div', 'txt clamp', t.root.text);
		tx.dir = 'auto';
		peek.appendChild(tx);
		if (t.replies.length)
			peek.appendChild(el('div', 'meta', count(t.replies.length)));
		peek.hidden = false;
		var r = node.getBoundingClientRect();
		placeNear(peek, r.right, r.top);
	}

	// Clicks inside an iframe (a map, a video) never reach this window, so in
	// pick mode each visible iframe gets a transparent catcher on top of it.
	function drawCatchers() {
		catchers.textContent = '';
		var frames = document.querySelectorAll('iframe, embed, object');
		for (var i = 0; i < frames.length; i++) {
			var r = frames[i].getBoundingClientRect();
			if (!r.width || !r.height || r.bottom < 0 || r.top > innerHeight) continue;
			var c = el('div', 'catcher');
			setBox(c, r, 0);
			c._target = frames[i];
			catchers.appendChild(c);
		}
	}

	// ---------------------------------------------------------------- threads
	function openThread(id, jump) {
		peek.hidden = true;
		if (composer && !composerDirty()) closeComposer();
		if (!inside(bubble)) threadFrom = focused();
		openId = id;
		bubble._placed = false;
		pausePage();
		var t = threadById(id);
		if (!t) return;
		renderBubble('');
		renderPanel();
		focusOn(bubble);
		schedule(400);
		var small = media('(max-width:640px)');
		if (!jump && !small) return;
		locate(t.root).then(function (found) {
			if (openId !== id) return;
			if (found && !jump) {              // a tap on a pin: scroll only when the sheet covers the words
				var r = found.getBoundingClientRect();
				if (r.top > 0 && r.bottom < innerHeight * .38) return;
			}
			if (found) {
				try { found.scrollIntoView({ block: small ? 'start' : 'center', inline: 'nearest',
					behavior: media('(prefers-reduced-motion:reduce)') ? 'instant' : 'smooth' }); } catch (e) { found.scrollIntoView(); }
				flashEl = found; flashUntil = Date.now() + 1800;
				bubble._placed = false;
				renderBubble(place(t.root).moved ? T('movedNote') : '');
				schedule(1900);
			} else {
				bubble._placed = false;
				renderBubble(T('gonePart'));
				schedule(100);
			}
		});
	}
	function media(q) { return !!window.matchMedia && window.matchMedia(q).matches; }
	function closeThread() {
		var was = inside(bubble), pin = pinNodes[openId];
		openId = null;
		bubble.hidden = true;
		bubbleFor = null;
		renderPanel();
		schedule();
		// the opener, else this thread's pin, else the list button
		if (was) focusBack(threadFrom, pin && pin.style.display !== 'none' ? pin : root.querySelector('.fab-list'));
	}

	function wait(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
	function visibleEl(c, strict) {
		if (onItsState(c) === false) return null;
		var p = c.anchor.quote && place(c);
		var e = !p ? resolve(c.anchor, strict) : strict && p.moved ? null : p.el;
		return e && e.getBoundingClientRect && (e.getBoundingClientRect().width || e.getBoundingClientRect().height) ? e : null;
	}

	// Find the commented part, bringing it back on screen when the page has
	// state (a walkthrough, slides, tabs): 1) already there, 2) the adapter
	// restores the saved state, 3) the adapter searches every state, 4) the
	// saved #hash. Resolves to the element, or null.
	function locate(c) {
		var e = visibleEl(c, true);
		if (e) return Promise.resolve(e);
		return Promise.resolve()
			.then(function () {
				if (A().restore && c.state) return Promise.resolve(A().restore(c.state)).then(function () { return wait(60); });
			})
			.then(function () {
				var e2 = visibleEl(c, true);
				if (e2) return e2;
				if (A().search) {
					var hit = null;
					return Promise.resolve(A().search(function () { return !!(hit = visibleEl(c, true)); }))
						.then(function () {
							if (hit) return hit;
							return Promise.resolve(A().search(function () { return !!(hit = visibleEl(c, false)); }))
								.then(function () { return hit; });
						});
				}
				if (c.state && c.state.hash && c.state.hash !== location.hash) {
					location.hash = c.state.hash;
					return wait(350).then(function () { return visibleEl(c, true) || visibleEl(c, false); });
				}
				return visibleEl(c, false);
			})
			.catch(function () { return null; });
	}

	// ---------------------------------------------------------------- pick mode
	function setPicking(on) {
		picking = on;
		if (on) selBtn.hidden = true;
		banner.hidden = !on;
		addBtn.classList.toggle('on', on);
		addBtn.querySelector('span').textContent = T(on ? 'cancel' : 'comment');
		document.documentElement.style.cursor = on ? 'crosshair' : '';
		if (on) { pausePage(); closeThread(); drawCatchers(); }
		else { hoverBox.style.display = 'none'; catchers.textContent = ''; hoverEl = null; }
	}

	function fromUi(e) { return e.target === host || (e.composedPath && e.composedPath().indexOf(host) !== -1); }
	function pageTarget(e) {
		if (fromUi(e)) {
			var path = e.composedPath ? e.composedPath() : [];
			for (var i = 0; i < path.length; i++) if (path[i] && path[i]._target) return path[i]._target;
			return null;
		}
		var t = e.target;
		return t && t.nodeType === 1 ? t : (t && t.parentElement) || null;
	}

	function onPointerMove(e) {
		if (!picking || composer) return;
		var t = pageTarget(e);
		if (!t || t === document.documentElement || t === document.body) { hoverBox.style.display = 'none'; hoverEl = null; return; }
		hoverEl = t;
		setBox(hoverBox, t.getBoundingClientRect(), 2);
		hoverBox.style.display = 'block';
	}

	// Swallow the press so the page does not act on it (no button fires, no
	// focus moves) while the reader is only pointing at the part.
	function onPress(e) {
		if (!picking) return;
		var t = pageTarget(e);
		if (!t) return;           // our own UI handles its own clicks
		e.preventDefault();
		e.stopImmediatePropagation();
	}
	function onClick(e) {
		if (!picking) {
			if (openId && !fromUi(e) && !replyDirty()) closeThread(); // click outside closes the bubble
			return;
		}
		var t = pageTarget(e);
		if (!t) return;
		e.preventDefault();
		e.stopImmediatePropagation();
		if (composer) {
			if (composerDirty()) { var ta = compose.querySelector('textarea'); ta.focus(); shake(compose); return; }
			closeComposer();
		}
		openComposer(t, e.clientX, e.clientY);
	}
	function shake(node) {
		node.classList.remove('shake'); void node.offsetWidth; node.classList.add('shake');
	}

	// Keys typed in the comment UI never reach the page. In pick mode the
	// page's playback keys are off too. Our own shortcuts are handled here,
	// because stopping the event at window capture also hides it from us.
	function onKey(e) {
		var ours = fromUi(e);
		if (e.type === 'keydown' && e.key === 'Escape' && (ours || picking || openId || panelOpen)) {
			e.preventDefault();
			e.stopImmediatePropagation();
			if (composer) { if (!composerDirty() || confirmDrop()) closeComposer(); return; }
			if (picking) { setPicking(false); return; }
			if (openId) { if (!replyDirty() || confirmDrop()) closeThread(); return; }
			if (panelOpen) closePanel();
			return;
		}
		if (ours) {
			if (e.type === 'keydown' && e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
				var path = e.composedPath ? e.composedPath() : [];
				for (var i = 0; i < path.length; i++) {
					if (path[i] && path[i].tagName === 'FORM') { e.preventDefault(); path[i].requestSubmit ? path[i].requestSubmit() : path[i].onsubmit(e); break; }
				}
			}
			// Focus on one of our buttons with nothing open (a pin, after Escape closed its thread): the
			// page keeps its own keys, so an arrow still turns the slide.
			if (!composer && !openId && !typing(e) && !/^(Enter| |Spacebar|Tab)$/.test(e.key)) return;
			e.stopImmediatePropagation();
			return;
		}
		// pick mode without a mouse: Enter on a focused part of the page comments on it
		var t = e.target;
		if (picking && !composer && e.type === 'keydown' && e.key === 'Enter' && t && t.nodeType === 1 &&
				t !== document.body && t !== document.documentElement) {
			e.preventDefault();
			e.stopImmediatePropagation();
			var r = t.getBoundingClientRect();
			openComposer(t, r.left + r.width / 2, r.top + r.height / 2);
			return;
		}
		if (picking && /^( |Spacebar|Arrow(Left|Right|Up|Down)|Enter|PageUp|PageDown)$/.test(e.key)) {
			e.stopImmediatePropagation();
		}
	}
	function confirmDrop() { return window.confirm(T('dropAsk')); }
	function typing(e) {
		var t = e.composedPath ? e.composedPath()[0] : e.target;
		return !!t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
	}

	// `c` starts a comment. Bubble phase, so the page's own handlers come first
	// and can keep the key with preventDefault; data-keys="off" turns it off.
	function onShortcut(e) {
		if (e.key !== 'c' || e.defaultPrevented || e.repeat || e.ctrlKey || e.metaKey || e.altKey ||
				ds.keys === 'off' || fromUi(e) || picking || composer) return;
		if (typing(e)) return;
		e.preventDefault();   // or the letter lands in the field that gets the focus
		if (!commentOnSelection()) setPicking(true);
	}

	// ---------------------------------------------------------------- wiring
	$('.fab-list').onclick = function () {
		panelOpen = !panelOpen;
		renderPanel();
		if (panelOpen) focusOn(panel);
		if (panelOpen && Date.now() - lastFetch > 5000) refresh();
	};
	selBtn.textContent = T('comment');
	selBtn.onmousedown = addBtn.onmousedown = function (e) { e.preventDefault(); };   // keep the selection
	selBtn.onclick = commentOnSelection;
	var selTimer = 0;
	document.addEventListener('selectionchange', function () {
		clearTimeout(selTimer);
		selTimer = setTimeout(offerSelection, 180);
	});
	addBtn.onclick = function () {
		if (!picking && !composer && commentOnSelection()) return;
		if (composer && composerDirty() && !confirmDrop()) return;
		closeComposer();
		setPicking(!picking);
	};
	$('.banner-x').onclick = function () { closeComposer(); setPicking(false); };

	window.addEventListener('keydown', onShortcut);
	window.addEventListener('keydown', onKey, true);
	window.addEventListener('keyup', onKey, true);
	window.addEventListener('keypress', onKey, true);
	window.addEventListener('pointerdown', onPress, true);
	window.addEventListener('mousedown', onPress, true);
	window.addEventListener('mouseup', onPress, true);
	window.addEventListener('pointerup', onPress, true);
	window.addEventListener('click', onClick, true);
	window.addEventListener('pointermove', onPointerMove, { capture: true, passive: true });
	window.addEventListener('scroll', function () { schedule(120); }, { capture: true, passive: true });
	window.addEventListener('resize', function () { schedule(120); });
	window.addEventListener('transitionend', function () { schedule(50); }, true);
	window.addEventListener('animationend', function () { schedule(50); }, true);
	window.addEventListener('hashchange', function () {
		var m = LINK.exec(location.hash);
		if (m) { linkId = m[1]; followLink(); }
		schedule(600);
	});
	window.addEventListener('online', retryFailed);
	document.addEventListener('visibilitychange', function () {
		if (document.visibilityState === 'visible' && Date.now() - lastFetch > 5000) refresh();
	});
	setInterval(function () { if (document.visibilityState === 'visible') refresh(); }, POLL_MS);
	setInterval(function () { refreshTimes(); }, 60000);
	function refreshTimes() { if (panelOpen) renderPanel(); if (openId) renderBubble(); }

	// Events that start inside the comment UI end at its edge. Without this, a
	// click on "Comment" or into the text box bubbles on to the page, and a deck
	// that turns the slide on any click (or swipe, or wheel) moves under the
	// reader. Our own handlers have already run by then: they sit inside the
	// shadow root, or on window in the capture phase.
	function shield() {
		var stop = function (e) { e.stopPropagation(); };
		['click', 'dblclick', 'auxclick', 'contextmenu', 'mousedown', 'mouseup', 'pointerdown', 'pointerup',
		 'input', 'change', 'focusin', 'focusout'].forEach(function (t) { host.addEventListener(t, stop); });
		['touchstart', 'touchmove', 'touchend', 'wheel'].forEach(function (t) {
			host.addEventListener(t, stop, { passive: true });
		});
	}

	function start() {
		var copy = function () { snapshot = document.documentElement.cloneNode(true); };
		if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', copy); else copy();
		mount();
		shield();
		new MutationObserver(function (list) {
			if (list.some(function (m) { return m.type !== 'attributes'; })) index = null;
			if (threads.length || picking || composer) schedule(700, true); // nothing on screen, nothing to redraw
		}).observe(document.body, { childList: true, subtree: true, attributes: true, characterData: true });
		pending.forEach(function (c) { if (c.status === 'sending') c.status = 'failed'; });
		if (FILE) {
			pending = [];
			loadFile();
			window.addEventListener('storage', function (e) { if (e.key === LOCAL_KEY) { loadFile(); changed(); } });
			window.addEventListener('beforeunload', function (e) { if (unsaved && local.length) { e.preventDefault(); e.returnValue = ''; } });
		}
		changed();
		refresh().then(retryFailed);
	}
	if (document.body) start(); else document.addEventListener('DOMContentLoaded', start);

	// test and console hook; not part of the page contract
	window.__artifactComments = { refresh: refresh, slug: SLUG, version: VERSION, owner: function () { return !!ownerKey; },
																threads: function () { return threads; } };

	// ---------------------------------------------------------------- style
	function CSS_TEXT() {
		return [
			':host{all:initial}',
			'.layer{position:fixed;inset:0;pointer-events:none;z-index:2147483000;font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#1f2328;direction:' + (LANG === 'ar' ? 'rtl' : 'ltr') + ';text-align:start}',
			'.layer *{box-sizing:border-box}',
			'[hidden]{display:none!important}',
			'button{font:inherit;color:inherit;cursor:pointer}',
			'.fab{position:fixed;bottom:18px;display:flex;gap:8px;pointer-events:auto}',
			'.fab.right{right:18px}.fab.left{left:18px}',
			'.fab button{display:flex;align-items:center;gap:6px;border:1px solid #d0d7de;background:#fff;border-radius:999px;padding:8px 14px;box-shadow:0 2px 10px rgba(0,0,0,.14)}',
			'.fab button:hover{background:#f6f8fa}',
			'.fab .count{background:#1c6e4f;color:#fff;border-radius:999px;padding:0 7px;font-size:12px;line-height:18px}',
			'.fab-add.on{background:#1c6e4f;border-color:#1c6e4f;color:#fff}.fab-add.on:hover{background:#145239}',
			'.banner{position:fixed;top:12px;left:50%;transform:translateX(-50%);background:#1c6e4f;color:#fff;border-radius:999px;padding:8px 10px 8px 16px;display:flex;gap:10px;align-items:center;pointer-events:auto;box-shadow:0 4px 16px rgba(0,0,0,.2);white-space:nowrap;max-width:calc(100vw - 24px)}',
			'.banner-x{background:rgba(255,255,255,.18);border:0;border-radius:999px;padding:3px 10px;color:#fff}',
			'.kbd{font-size:11px;opacity:.8;border:1px solid rgba(255,255,255,.5);border-radius:4px;padding:0 5px}',
			'.hover{position:fixed;display:none;border:2px solid #1c6e4f;background:rgba(28,110,79,.06);border-radius:4px;pointer-events:none}',
			'.flash{position:fixed;display:none;border:3px solid #e0a52e;border-radius:6px;pointer-events:none;animation:ac-flash .18s ease-out}',
			'@keyframes ac-flash{from{opacity:0}}',
			'.catcher{position:fixed;pointer-events:auto;cursor:crosshair;background:transparent}',
			'.pin{position:fixed;pointer-events:auto;width:28px;height:28px;margin:-28px 0 0 0;border-radius:14px 14px 14px 3px;border:2px solid #fff;background:#1c6e4f;color:#fff;font:700 12px/24px system-ui,sans-serif;text-align:center;padding:0;box-shadow:0 2px 8px rgba(0,0,0,.35);transition:transform .12s}',
			'.pin:hover{transform:scale(1.12);transform-origin:bottom left}',
			'.pin.on{background:#0d3b2a;transform:scale(1.15);transform-origin:bottom left}',
			'.pin.failed{background:#b42318}',
			'.bubble,.compose,.peek,.panel{position:fixed;pointer-events:auto;background:#fff;border:1px solid #e1e4e8;border-radius:12px;box-shadow:0 2px 6px rgba(0,0,0,.08),0 12px 32px rgba(0,0,0,.16)}',
			'.bubble,.compose{width:min(320px,calc(100vw - 16px));padding:12px;max-height:calc(100vh - 84px);display:flex;flex-direction:column}',
			'.peek{width:min(240px,calc(100vw - 16px));padding:8px 10px;font-size:13px;pointer-events:none}',
			'.bubble-head{display:flex;align-items:center;gap:8px;margin-bottom:6px}',
			'.bubble-head .where{flex:1;color:#57606a;font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}',
			'.bubble-head b{flex:1}',
			'.num{flex:none;display:inline-block;min-width:22px;height:22px;border-radius:11px 11px 11px 3px;background:#1c6e4f;color:#fff;font-size:11px;font-weight:700;line-height:22px;text-align:center;padding:0 5px}',
			'.x{border:0;background:none;font-size:20px;line-height:1;color:#57606a;padding:0 4px;border-radius:6px}.x:hover{background:#f3f4f6;color:#1f2328}',
			'.note{background:#fff8e6;border:1px solid #f0d9a0;border-radius:8px;padding:6px 8px;font-size:12px;margin-bottom:6px}',
			'.quote{color:#57606a;font-size:12px;border-inline-start:3px solid #d0d7de;padding-inline-start:8px;margin-bottom:6px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}',
			'.msgs{overflow:auto;min-height:0;flex:1 1 auto;margin:0 -4px;padding:0 4px}',
			'.msg{padding:8px 0;border-top:1px solid #eef0f2}.msg:first-child{border-top:0}',
			'.msg-head{display:flex;align-items:center;gap:8px}',
			'.avatar{flex:none;width:24px;height:24px;border-radius:50%;background:#e7f2ed;color:#1c6e4f;font-size:10px;font-weight:700;line-height:24px;text-align:center}',
			'.who{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:60%}',
			'.when{color:#6e7781;font-size:12px;margin-inline-start:auto;white-space:nowrap}',
			'.txt{white-space:pre-wrap;overflow-wrap:anywhere;margin-top:4px}',
			'.clamp{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}',
			'.status{font-size:12px;color:#6e7781;margin-top:2px}.status.failed{color:#b42318}',
			'.del{border:0;background:none;padding:0 2px;color:#6e7781;font-size:12px}.del:hover{color:#b42318;text-decoration:underline}',
			'.link{border:0;background:none;padding:0;color:#1c6e4f;font-weight:600;font-size:12px}.link:hover{text-decoration:underline}',
			'.form{display:flex;flex-direction:column;gap:6px;margin-top:8px}',
			'.compose .form{margin-top:0}',
			'.where{color:#57606a;font-size:12px}',
			'.as{font-size:12px;color:#57606a}',
			'input.name,textarea.text{width:100%;border:1px solid #d0d7de;border-radius:8px;padding:7px 9px;font:inherit;color:inherit;background:#fff;resize:vertical}',
			'input.name:focus,textarea.text:focus{outline:2px solid #1c6e4f;outline-offset:-1px;border-color:#1c6e4f}',
			'.actions{display:flex;align-items:center;justify-content:flex-end;gap:8px}',
			'.hint{color:#6e7781;font-size:11px;margin-inline-end:auto}',
			'.primary{border:0;border-radius:8px;background:#1c6e4f;color:#fff;padding:7px 14px;font-weight:600}.primary:hover{background:#145239}',
			'.panel{bottom:66px;width:min(360px,calc(100vw - 24px));max-height:min(70vh,calc(100vh - 90px));display:flex;flex-direction:column;overflow:hidden}',
			'.panel{right:18px}',
			'.panel-head{display:flex;align-items:center;justify-content:space-between;padding:10px 12px;border-bottom:1px solid #eef0f2}',
			'.panel-tools{display:flex;align-items:center;gap:8px}',
			'.rows{overflow:auto;padding:4px}',
			'.row{display:block;width:100%;text-align:start;border:0;background:none;border-radius:8px;padding:8px 10px}',
			'.row:hover{background:#f6f8fa}.row.on{background:#e7f2ed}',
			'.row-head{display:flex;align-items:center;gap:8px;margin-bottom:2px}',
			'.meta{color:#1c6e4f;font-size:12px;margin-top:2px}',
			'.empty{padding:12px;margin:0;color:#57606a}',
			'.panel-foot{flex:none;padding:6px 12px;border-top:1px solid #eef0f2;color:#6e7781;font-size:11px}',
			'.foot-link{color:#1c6e4f;text-decoration:underline}.foot-link:hover{color:#145239}',
			'.shake{animation:ac-shake .18s}',
			'@keyframes ac-shake{25%{transform:translateX(-4px)}75%{transform:translateX(4px)}}',
			'.filters{display:flex;gap:4px;padding:6px 8px;border-bottom:1px solid #eef0f2}',
			'.filter{border:1px solid #d0d7de;background:#fff;border-radius:999px;padding:2px 10px;font-size:12px}',
			'.filter[aria-pressed=true]{background:#1c6e4f;border-color:#1c6e4f;color:#fff}',
			'.thread-tools{display:flex;justify-content:flex-end;align-items:center;gap:12px;margin-top:4px;padding-top:8px;border-top:1px solid #eef0f2}',
			'.mark{border:1px solid #d0d7de;background:#fff;border-radius:8px;padding:3px 10px;font-size:12px}.mark:hover{background:#f6f8fa}',
			'.pin.is-done{background:#57606a}',
			'.selbtn{position:fixed;pointer-events:auto;box-shadow:0 3px 12px rgba(0,0,0,.28)}',
			'.sug{font-size:13px;margin-top:4px;overflow-wrap:anywhere}.sug del{color:#b42318}.sug ins{color:#1c6e4f;text-decoration:none;background:#e7f2ed}',
			'.share{padding:8px 12px;border-bottom:1px solid #eef0f2;background:#fff8e6;font-size:12px}.share p{margin:0 0 6px}',
			'.share-actions{display:flex;flex-wrap:wrap;gap:6px}.share .primary{padding:3px 10px;font-size:12px}',
			'.copybox{position:fixed;left:-9999px;top:0;pointer-events:auto}',
			'.switch{font-size:12px;display:flex;align-items:center;gap:4px}',
			'@media (max-width:640px){.bubble,.compose,.panel{left:0!important;right:0!important;bottom:0!important;top:auto!important;width:auto;max-height:60vh;border-radius:16px 16px 0 0}',
			'.panel{z-index:2}.bubble{z-index:3}.compose{z-index:4;overflow:auto}input.name,textarea.text{font-size:16px}.hint{visibility:hidden}}',
			'@media (prefers-reduced-motion:reduce){.layer *{animation:none!important;transition:none!important}}',
			'@media print{.layer{display:none}}'
		].join('\n') + (POSITION === 'left' ? '\n.panel{right:auto;left:18px}' : '');
	}
})();
