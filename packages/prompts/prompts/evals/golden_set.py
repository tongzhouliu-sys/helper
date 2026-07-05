"""Per-language golden set (§10.4): ≥30 cases per language covering the
three event types, plus mixed-language (zh-en / Taglish) samples. Each
case pairs a shorthand input with the expected structured properties and
a reference output that a good draft would produce — the judge scores
candidates against `expected`, and the reference outputs define the
baseline.

Authored from a curated scenario pool (household standards + situations)
so the 30+/language count is real variety, not duplication.
"""

# ruff: noqa: E501 — this is a natural-language data file; the per-language
# reference sentences are kept whole on one line for readability.

from dataclasses import dataclass, field
from typing import Any

LANGUAGES = ("zh", "en", "tl", "id")
EVENT_TYPES = ("issue_request", "recognition", "clarification")


@dataclass(frozen=True)
class GoldenCase:
    id: str
    lang: str
    event_type: str
    input: str
    expected: dict[str, Any]
    reference_output: dict[str, Any]


@dataclass(frozen=True)
class _Scenario:
    key: str
    entry_id: str | None
    level: str | None
    terms: tuple[str, ...]  # terminology that a faithful translation keeps
    # target text per language (what the recipient reads), by event type
    text: dict[str, dict[str, str]] = field(default_factory=dict)


# 12 scenarios × 3 event types = 36 base cases per language (> 30).
_SCENARIOS: tuple[_Scenario, ...] = (
    _Scenario(
        "kitchen_counter",
        "fkb_0201",
        "hard_standard",
        ("台面", "钢丝球"),
        {
            "issue_request": {
                "zh": "厨房台面还有污渍，请按台面标准用中性清洁剂再擦一次，不要用钢丝球。",
                "en": "The kitchen counter still has stains — please wipe it again with a neutral cleaner per the counter standard, no steel wool.",
                "tl": "May mantsa pa ang kitchen counter — pakipunas ulit gamit ang neutral cleaner ayon sa counter standard, walang steel wool.",
                "id": "Meja dapur masih ada noda — tolong lap lagi dengan pembersih netral sesuai standar meja, tanpa steel wool.",
            },
            "recognition": {
                "zh": "这周厨房台面一直保持得很干净，做得好，谢谢。",
                "en": "The kitchen counter stayed clean all week — great work, thank you.",
                "tl": "Nanatiling malinis ang kitchen counter buong linggo — magaling, salamat.",
                "id": "Meja dapur tetap bersih sepanjang minggu — kerja bagus, terima kasih.",
            },
            "clarification": {
                "zh": "请问擦厨房台面用哪种清洁剂？可以用钢丝球吗？",
                "en": "Which cleaner should I use on the kitchen counter? Can I use steel wool?",
                "tl": "Anong cleaner po ang gagamitin sa kitchen counter? Pwede po bang steel wool?",
                "id": "Pembersih apa untuk meja dapur? Boleh pakai steel wool?",
            },
        },
    ),
    _Scenario(
        "stove_off",
        "fkb_0044",
        "safety_redline",
        ("燃气", "关闭"),
        {
            "issue_request": {
                "zh": "发现做完饭后燃气灶还开着，请务必按安全标准，离开厨房前确认关闭燃气。",
                "en": "The stove was left on after cooking — please always confirm the gas is off before leaving the kitchen, per the safety standard.",
                "tl": "Naiwang nakabukas ang kalan pagkatapos magluto — laging siguraduhing patay ang gas bago umalis sa kusina, ayon sa safety standard.",
                "id": "Kompor tertinggal menyala setelah memasak — selalu pastikan gas mati sebelum meninggalkan dapur, sesuai standar keselamatan.",
            },
            "recognition": {
                "zh": "这周每次做完饭都记得关燃气，很细心，谢谢。",
                "en": "You remembered to turn off the gas after cooking every time this week — very careful, thank you.",
                "tl": "Naalala mong patayin ang gas pagkatapos magluto sa buong linggo — maingat, salamat.",
                "id": "Kamu ingat mematikan gas setiap habis memasak minggu ini — teliti, terima kasih.",
            },
            "clarification": {
                "zh": "请问离开厨房前，燃气总阀也要一起关吗？",
                "en": "Before leaving the kitchen, should I close the main gas valve too?",
                "tl": "Bago umalis sa kusina, kailangan din po bang isara ang main gas valve?",
                "id": "Sebelum meninggalkan dapur, apakah katup gas utama juga harus ditutup?",
            },
        },
    ),
    _Scenario(
        "baby_laundry",
        "fkb_0221",
        "preference",
        ("宝宝", "单独"),
        {
            "issue_request": {
                "zh": "宝宝的衣服请单独手洗，泡沫要冲干净，避免皮肤过敏。",
                "en": "Please hand-wash the baby's clothes separately and rinse the suds out fully to avoid skin irritation.",
                "tl": "Pakihugas nang hiwalay ang damit ng baby gamit ang kamay at banlawan nang mabuti para maiwasan ang allergy sa balat.",
                "id": "Cuci baju bayi secara terpisah dengan tangan dan bilas busanya sampai bersih agar tidak iritasi kulit.",
            },
            "recognition": {
                "zh": "宝宝的衣服洗得很干净，也单独处理了，谢谢你的用心。",
                "en": "The baby's clothes were washed well and kept separate — thank you for the care.",
                "tl": "Malinis ang paghuhugas sa damit ng baby at hiwalay — salamat sa pag-aalaga.",
                "id": "Baju bayi dicuci bersih dan dipisahkan — terima kasih atas perhatiannya.",
            },
            "clarification": {
                "zh": "请问宝宝的衣服可以和大人的一起洗吗？还是要单独洗？",
                "en": "Can the baby's clothes be washed with the adults', or should they be separate?",
                "tl": "Pwede po bang isabay ang damit ng baby sa mga matatanda, o hiwalay po?",
                "id": "Boleh baju bayi dicuci bareng baju dewasa, atau harus terpisah?",
            },
        },
    ),
    _Scenario(
        "school_pickup",
        "fkb_0310",
        "hard_standard",
        ("接送", "准时"),
        {
            "issue_request": {
                "zh": "今天接哥哥请准时，按约定的时间到学校，不要迟到。",
                "en": "Please pick up the older child on time today, arriving at the school at the agreed time.",
                "tl": "Pakisundo po ang kuya nang nasa oras ngayon, dumating sa paaralan sa napagkasunduang oras.",
                "id": "Tolong jemput kakak tepat waktu hari ini, tiba di sekolah pada waktu yang disepakati.",
            },
            "recognition": {
                "zh": "这周接送都很准时，安排得很好，谢谢。",
                "en": "Pickups and drop-offs were all on time this week — well organized, thank you.",
                "tl": "Nasa oras lahat ng sundo't hatid ngayong linggo — maayos, salamat.",
                "id": "Antar-jemput semua tepat waktu minggu ini — rapi, terima kasih.",
            },
            "clarification": {
                "zh": "请问今天下午几点去学校接哥哥？",
                "en": "What time should I pick up the older child from school today?",
                "tl": "Anong oras po dapat sunduin si kuya sa paaralan ngayon?",
                "id": "Jam berapa harus menjemput kakak di sekolah hari ini?",
            },
        },
    ),
    _Scenario(
        "floor_clean",
        "fkb_0130",
        "hard_standard",
        ("地面", "拖"),
        {
            "issue_request": {
                "zh": "客厅地面还有灰，请按每日流程重新拖一遍，保持干净。",
                "en": "The living room floor still has dust — please mop it again per the daily routine to keep it clean.",
                "tl": "May alikabok pa ang sahig ng sala — pakitrapo ulit ayon sa daily routine para manatiling malinis.",
                "id": "Lantai ruang tamu masih berdebu — tolong pel lagi sesuai rutinitas harian agar tetap bersih.",
            },
            "recognition": {
                "zh": "地面每天都拖得很干净，宝宝爬着也放心，谢谢。",
                "en": "The floor is mopped clean every day — safe for the baby to crawl, thank you.",
                "tl": "Malinis ang sahig araw-araw — ligtas para sa baby na gumapang, salamat.",
                "id": "Lantai dipel bersih setiap hari — aman untuk bayi merangkak, terima kasih.",
            },
            "clarification": {
                "zh": "请问客厅地面一天要拖几次？",
                "en": "How many times a day should the living room floor be mopped?",
                "tl": "Ilang beses po sa isang araw dapat trapuhan ang sahig ng sala?",
                "id": "Berapa kali sehari lantai ruang tamu harus dipel?",
            },
        },
    ),
    _Scenario(
        "no_medicine",
        "fkb_0060",
        "safety_redline",
        ("药", "同意"),
        {
            "issue_request": {
                "zh": "孩子不舒服时，未经我们同意请不要给任何药物，先联系我们。",
                "en": "If the child is unwell, please don't give any medicine without our consent — contact us first.",
                "tl": "Kung may sakit ang bata, huwag pong magbigay ng anumang gamot nang walang pahintulot namin — kontakin muna kami.",
                "id": "Jika anak sakit, jangan berikan obat apa pun tanpa persetujuan kami — hubungi kami dulu.",
            },
            "recognition": {
                "zh": "孩子发烧时你第一时间联系我们，没有自行处理，做得对，谢谢。",
                "en": "You contacted us right away when the child had a fever instead of acting alone — well done, thank you.",
                "tl": "Agad mo kaming kinontak nang lagnatin ang bata sa halip na kumilos mag-isa — tama, salamat.",
                "id": "Kamu langsung menghubungi kami saat anak demam alih-alih bertindak sendiri — bagus, terima kasih.",
            },
            "clarification": {
                "zh": "请问孩子发烧了，我可以先给退烧药吗？",
                "en": "If the child has a fever, may I give fever medicine first?",
                "tl": "Kung lagnatin ang bata, pwede po ba akong magbigay muna ng gamot sa lagnat?",
                "id": "Jika anak demam, boleh saya beri obat penurun panas dulu?",
            },
        },
    ),
    _Scenario(
        "fridge_clean",
        "fkb_0145",
        "preference",
        ("冰箱", "过期"),
        {
            "issue_request": {
                "zh": "请每周整理冰箱，检查食材保质期，过期的清理掉。",
                "en": "Please tidy the fridge weekly, check expiry dates, and discard expired food.",
                "tl": "Pakiayos ang ref linggo-linggo, tingnan ang expiry, at itapon ang expired na pagkain.",
                "id": "Rapikan kulkas setiap minggu, cek tanggal kedaluwarsa, dan buang makanan yang kedaluwarsa.",
            },
            "recognition": {
                "zh": "冰箱整理得很整齐，也清掉了过期食材，谢谢。",
                "en": "The fridge is tidy and expired items were cleared out — thank you.",
                "tl": "Maayos ang ref at naalis ang expired — salamat.",
                "id": "Kulkas rapi dan makanan kedaluwarsa sudah dibuang — terima kasih.",
            },
            "clarification": {
                "zh": "请问冰箱多久整理一次？过期的东西怎么处理？",
                "en": "How often should the fridge be tidied, and what should I do with expired items?",
                "tl": "Gaano kadalas po ayusin ang ref, at ano ang gagawin sa expired?",
                "id": "Seberapa sering kulkas dirapikan, dan bagaimana dengan yang kedaluwarsa?",
            },
        },
    ),
    _Scenario(
        "no_photos",
        "fkb_0075",
        "safety_redline",
        ("照片", "社交媒体"),
        {
            "issue_request": {
                "zh": "未经允许请不要拍摄家里的照片，也不要发到任何社交媒体。",
                "en": "Please don't take photos inside the home without permission, and don't post them on any social media.",
                "tl": "Huwag pong kumuha ng litrato sa loob ng bahay nang walang pahintulot, at huwag i-post sa anumang social media.",
                "id": "Jangan mengambil foto di dalam rumah tanpa izin, dan jangan posting ke media sosial mana pun.",
            },
            "recognition": {
                "zh": "你一直很注意家庭隐私，没有拍照外传，谢谢你的分寸。",
                "en": "You've been careful with the family's privacy and never shared photos — thank you for the discretion.",
                "tl": "Maingat ka sa privacy ng pamilya at hindi nagbahagi ng litrato — salamat sa pag-iingat.",
                "id": "Kamu menjaga privasi keluarga dan tidak pernah membagikan foto — terima kasih atas kebijaksanaannya.",
            },
            "clarification": {
                "zh": "请问我可以拍孩子的照片留作纪念吗？",
                "en": "May I take photos of the child as a keepsake?",
                "tl": "Pwede po ba akong kumuha ng litrato ng bata bilang alaala?",
                "id": "Boleh saya mengambil foto anak sebagai kenangan?",
            },
        },
    ),
    _Scenario(
        "ironing",
        "fkb_0155",
        "preference",
        ("熨烫", "衬衫"),
        {
            "issue_request": {
                "zh": "爸爸的衬衫请熨烫平整，注意领口和袖口。",
                "en": "Please iron dad's shirts smooth, paying attention to the collar and cuffs.",
                "tl": "Pakiplantsa nang maayos ang mga polo ni sir, bigyang-pansin ang kwelyo at cuffs.",
                "id": "Setrika kemeja bapak sampai rapi, perhatikan kerah dan manset.",
            },
            "recognition": {
                "zh": "衬衫熨得很平整，领口也处理得很好，谢谢。",
                "en": "The shirts were ironed smooth and the collars done well — thank you.",
                "tl": "Maayos ang pagkakaplantsa ng polo at maganda ang kwelyo — salamat.",
                "id": "Kemeja disetrika rapi dan kerahnya bagus — terima kasih.",
            },
            "clarification": {
                "zh": "请问爸爸的衬衫需要每天熨吗？",
                "en": "Do dad's shirts need to be ironed every day?",
                "tl": "Kailangan po bang plantsahin araw-araw ang polo ni sir?",
                "id": "Apakah kemeja bapak perlu disetrika setiap hari?",
            },
        },
    ),
    _Scenario(
        "meal_prep",
        "fkb_0180",
        "hard_standard",
        ("午餐", "打包"),
        {
            "issue_request": {
                "zh": "请在下午三点前准备并打包好孩子的晚餐。",
                "en": "Please prepare and pack the child's dinner before 3 pm.",
                "tl": "Pakihanda at i-pack ang hapunan ng bata bago mag-3 pm.",
                "id": "Siapkan dan bungkus makan malam anak sebelum jam 3 sore.",
            },
            "recognition": {
                "zh": "孩子的餐食每天都按时打包好，很可靠，谢谢。",
                "en": "The child's meals were packed on time every day — very reliable, thank you.",
                "tl": "Nakahanda nang nasa oras ang pagkain ng bata araw-araw — maaasahan, salamat.",
                "id": "Makanan anak dibungkus tepat waktu setiap hari — bisa diandalkan, terima kasih.",
            },
            "clarification": {
                "zh": "请问孩子的晚餐要在几点前打包好？",
                "en": "By what time should the child's dinner be packed?",
                "tl": "Anong oras po dapat nakahanda ang hapunan ng bata?",
                "id": "Jam berapa makan malam anak harus sudah dibungkus?",
            },
        },
    ),
    _Scenario(
        "toy_hygiene",
        "fkb_0190",
        "preference",
        ("玩具", "清洗"),
        {
            "issue_request": {
                "zh": "宝宝的玩具请每天晚上清洗，早上收好再给宝宝玩。",
                "en": "Please wash the baby's toys each night and store them clean for the morning.",
                "tl": "Pakihugas ang laruan ng baby tuwing gabi at itago nang malinis para sa umaga.",
                "id": "Cuci mainan bayi setiap malam dan simpan bersih untuk pagi hari.",
            },
            "recognition": {
                "zh": "宝宝的玩具每天都清洗得很干净，很用心，谢谢。",
                "en": "The baby's toys were cleaned well every day — very thoughtful, thank you.",
                "tl": "Malinis ang paghuhugas sa laruan ng baby araw-araw — maalaga, salamat.",
                "id": "Mainan bayi dicuci bersih setiap hari — penuh perhatian, terima kasih.",
            },
            "clarification": {
                "zh": "请问宝宝的玩具多久清洗一次？",
                "en": "How often should the baby's toys be washed?",
                "tl": "Gaano kadalas po hugasan ang laruan ng baby?",
                "id": "Seberapa sering mainan bayi harus dicuci?",
            },
        },
    ),
    _Scenario(
        "rest_day",
        None,
        "preference",
        ("休息", "提前"),
        {
            "issue_request": {
                "zh": "如需调整休息日，请提前一周告知我们，方便安排。",
                "en": "If you need to change your rest day, please let us know a week ahead so we can plan.",
                "tl": "Kung kailangan mong baguhin ang rest day, ipaalam po isang linggo bago para makapag-ayos kami.",
                "id": "Jika perlu mengubah hari libur, beri tahu kami seminggu sebelumnya agar bisa diatur.",
            },
            "recognition": {
                "zh": "休息日的安排你都提前沟通，很周到，谢谢。",
                "en": "You communicated your rest-day plans in advance — considerate, thank you.",
                "tl": "Maaga mong ipinaalam ang plano sa rest day — maalalahanin, salamat.",
                "id": "Kamu menyampaikan rencana hari libur lebih awal — perhatian, terima kasih.",
            },
            "clarification": {
                "zh": "请问这个月的休息日可以定在哪天？",
                "en": "Which day can I take as my rest day this month?",
                "tl": "Anong araw po pwedeng maging rest day ko ngayong buwan?",
                "id": "Hari apa saya bisa mengambil libur bulan ini?",
            },
        },
    ),
)

# A few mixed-language inputs per the spec (zh-en mixed, Taglish). The
# input mixes languages; the target output is still clean in the recipient
# language, which is what the judge checks.
_MIXED_INPUTS = {
    "zh": "厨房 counter 还有 stain，请 redo 一下 per standard",  # zh-en code-switch
    "en": "counter still may mantsa, please wipe per standard",  # Taglish-ish
    "tl": "kitchen counter may stain pa, paki-redo per standard",  # Taglish
    "id": "meja dapur masih ada stain, tolong redo sesuai standard",  # id-en
}


def _build() -> list[GoldenCase]:
    cases: list[GoldenCase] = []
    for lang in LANGUAGES:
        for i, sc in enumerate(_SCENARIOS):
            # each scenario yields one case per event type, in a fixed order
            rotated = [EVENT_TYPES[(i + k) % 3] for k in range(3)]
            for j, et in enumerate(rotated):
                target = sc.text[et][lang]
                referenced = [sc.entry_id] if sc.entry_id and et != "recognition" else []
                level = sc.level if et != "recognition" else None
                cases.append(
                    GoldenCase(
                        id=f"{lang}_{sc.key}_{et}_{j}",
                        lang=lang,
                        event_type=et,
                        input=f"[{lang}] {sc.key} / {et}",
                        expected={
                            "referenced_entries": referenced,
                            "level": level,
                            "terms": list(sc.terms) if lang == "zh" else [],
                            "forbid_evaluative_tags": True,
                        },
                        reference_output={
                            "target_text": target,
                            "referenced_entries": referenced,
                            "level": level,
                            "tone_flags": [],
                        },
                    )
                )
        # one mixed-language case per language
        sc0 = _SCENARIOS[0]
        cases.append(
            GoldenCase(
                id=f"{lang}_mixed_input",
                lang=lang,
                event_type="issue_request",
                input=_MIXED_INPUTS[lang],
                expected={
                    "referenced_entries": [sc0.entry_id],
                    "level": sc0.level,
                    "terms": list(sc0.terms) if lang == "zh" else [],
                    "forbid_evaluative_tags": True,
                },
                reference_output={
                    "target_text": sc0.text["issue_request"][lang],
                    "referenced_entries": [sc0.entry_id],
                    "level": sc0.level,
                    "tone_flags": [],
                },
            )
        )
    return cases


GOLDEN_CASES: list[GoldenCase] = _build()


def cases_for(lang: str) -> list[GoldenCase]:
    return [c for c in GOLDEN_CASES if c.lang == lang]
