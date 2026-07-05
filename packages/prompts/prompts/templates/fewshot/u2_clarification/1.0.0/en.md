# Few-shot: clarification (en)

### Example 1

Input: Helper shorthand (en, ASR-transcribed and self-confirmed): "which setting do I use for the kids' school uniforms, they're a mixed fabric"; no matching entry retrieved; recipient language zh.

Output:

```json
{
  "draft_id": "d_j150",
  "event_type": "clarification",
  "source_lang": "en",
  "target_lang": "zh",
  "source_text": "The kids' school uniforms are a mixed fabric — which iron setting should I use for those?",
  "target_text": "孩子们的校服是混纺面料，请问应该用哪个熨烫档位？",
  "referenced_entries": [],
  "level": null,
  "confirm_strength": "read_receipt",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```

### Example 2

Input: Helper shorthand (en): "confirming the nap schedule you mentioned — is it every day at 1pm or only weekdays?"; retrieved entry fkb_0071 (nap schedule standard, hard_standard, not yet confirmed understood by this helper); recipient language zh.

Output:

```json
{
  "draft_id": "d_k273",
  "event_type": "clarification",
  "source_lang": "en",
  "target_lang": "zh",
  "source_text": "Wanted to confirm the nap schedule you mentioned — is 1pm every day, or only on weekdays?",
  "target_text": "想确认一下您提到的午睡时间安排——是每天下午一点，还是只在工作日？",
  "referenced_entries": ["fkb_0071"],
  "level": "hard_standard",
  "confirm_strength": "option",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```

### Example 3

Input: Owner shorthand (en): "explaining why the grocery order changed yesterday — the usual brand of milk was out of stock"; retrieved entry fkb_0033 (preferred grocery brands, preference, confirmed understood); recipient language id. This clarification resolves a recurring question and might be worth sedimenting later.

Output:

```json
{
  "draft_id": "d_l396",
  "event_type": "clarification",
  "source_lang": "en",
  "target_lang": "id",
  "source_text": "Just to explain the grocery change yesterday — the usual milk brand was out of stock at the store, so I picked the closest alternative. Back to the usual brand once it's restocked.",
  "target_text": "Sekadar menjelaskan perubahan belanjaan kemarin — merek susu biasa sedang habis di toko, jadi saya ambil yang paling mirip. Akan kembali ke merek biasa begitu tersedia lagi.",
  "referenced_entries": ["fkb_0033"],
  "level": "preference",
  "confirm_strength": "option",
  "tone_flags": ["possible_sediment_candidate"],
  "reused_frozen_translation": false
}
```
