# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""The words the engine itself writes on a page, in the language of "lang:"."""

KEYS = ('contents', 'ask', 'rec', 'why', 'owner', 'date', 'source', 'sources', 'was', 'before', 'after', 'today',
        'yes', 'no', 'criterion', 'series', 'done', 'open', 'link', 'theme')

TABLE = {
    'en': 'Contents|What we ask|Recommendation|Why|Owner|Decide by|Source|Sources|was|Before|After|Today|Yes|No|Criterion|Series|done|open|Link to this section|Switch light and dark',
    'id': 'Daftar isi|Yang kami minta|Rekomendasi|Alasan|Penanggung jawab|Putuskan sebelum|Sumber|Sumber|sebelumnya|Sebelum|Sesudah|Hari ini|Ya|Tidak|Kriteria|Seri|selesai|belum|Tautan ke bagian ini|Ganti terang atau gelap',
    'ms': 'Kandungan|Apa yang kami minta|Cadangan|Sebab|Pemilik|Putuskan sebelum|Sumber|Sumber|dahulu|Sebelum|Selepas|Hari ini|Ya|Tidak|Kriteria|Siri|selesai|belum|Pautan ke bahagian ini|Tukar cerah atau gelap',
    'es': 'Contenido|Lo que pedimos|Recomendación|Por qué|Responsable|Decidir antes de|Fuente|Fuentes|antes|Antes|Después|Hoy|Sí|No|Criterio|Serie|hecho|pendiente|Enlace a esta sección|Cambiar claro u oscuro',
    'pt': 'Conteúdo|O que pedimos|Recomendação|Por quê|Responsável|Decidir até|Fonte|Fontes|era|Antes|Depois|Hoje|Sim|Não|Critério|Série|feito|pendente|Link para esta seção|Alternar claro e escuro',
    'fr': 'Sommaire|Ce que nous demandons|Recommandation|Pourquoi|Responsable|Décider avant|Source|Sources|avant|Avant|Après|Aujourd’hui|Oui|Non|Critère|Série|fait|à faire|Lien vers cette section|Basculer clair ou sombre',
    'de': 'Inhalt|Unsere Bitte|Empfehlung|Warum|Verantwortlich|Entscheiden bis|Quelle|Quellen|vorher|Vorher|Nachher|Heute|Ja|Nein|Kriterium|Reihe|erledigt|offen|Link zu diesem Abschnitt|Hell oder dunkel',
    'it': 'Indice|Cosa chiediamo|Raccomandazione|Perché|Responsabile|Decidere entro|Fonte|Fonti|prima|Prima|Dopo|Oggi|Sì|No|Criterio|Serie|fatto|da fare|Link a questa sezione|Chiaro o scuro',
    'nl': 'Inhoud|Wat we vragen|Advies|Waarom|Eigenaar|Beslissen vóór|Bron|Bronnen|was|Voor|Na|Vandaag|Ja|Nee|Criterium|Reeks|klaar|open|Link naar dit onderdeel|Licht of donker',
    'tr': 'İçindekiler|İsteğimiz|Öneri|Neden|Sorumlu|Karar tarihi|Kaynak|Kaynaklar|önceki|Önce|Sonra|Bugün|Evet|Hayır|Ölçüt|Seri|tamam|açık|Bu bölümün bağlantısı|Açık veya koyu',
    'ar': 'المحتويات|ما نطلبه|التوصية|السبب|المسؤول|القرار قبل|المصدر|المصادر|كان|قبل|بعد|اليوم|نعم|لا|المعيار|السلسلة|تم|مفتوح|رابط هذا القسم|فاتح أو داكن',
    'he': 'תוכן|מה אנחנו מבקשים|המלצה|למה|אחראי|להחליט עד|מקור|מקורות|היה|לפני|אחרי|היום|כן|לא|קריטריון|סדרה|בוצע|פתוח|קישור לחלק זה|בהיר או כהה',
    'hi': 'विषय सूची|हमारा अनुरोध|सुझाव|क्यों|ज़िम्मेदार|निर्णय तारीख|स्रोत|स्रोत|पहले था|पहले|बाद में|आज|हाँ|नहीं|मापदंड|शृंखला|पूरा|बाकी|इस भाग का लिंक|हल्का या गहरा',
    'ja': '目次|お願い|提案|理由|担当|決定期限|出典|出典|以前|導入前|導入後|今日|はい|いいえ|基準|系列|完了|未完了|この節へのリンク|明暗を切り替え',
    'ko': '목차|요청 사항|권장안|이유|담당|결정 기한|출처|출처|이전|이전|이후|오늘|예|아니요|기준|계열|완료|미완료|이 섹션 링크|밝게 또는 어둡게',
    'zh': '目录|我们的请求|建议|理由|负责人|决定期限|来源|来源|原为|之前|之后|今天|是|否|标准|系列|已完成|未完成|本节链接|切换明暗',
}


def words_for(lang, override=''):
    """(words, wrong names). override is "owner=PIC, why=Reason" from the header."""
    out = dict(zip(KEYS, TABLE.get(lang.split('-')[0].lower(), TABLE['en']).split('|')))
    wrong = []
    for part in str(override or '').split(','):
        key, sep, value = part.partition('=')
        key = key.strip().lower()
        if sep and key in out and value.strip():
            out[key] = value.strip().strip('"')
        elif part.strip():
            wrong.append(part.strip())
    return out, wrong
