# Few-shot: clarification (tl)

### Example 1 (helper asks a question, Tagalog → Chinese)

Input: Helper shorthand (tl): "anong oras po dapat sunduin si kuya mamaya?"; retrieved entry fkb_0310 (school pickup schedule, hard_standard); recipient language zh.

Output:

```json
{
  "draft_id": "d_tl_c1",
  "event_type": "clarification",
  "source_lang": "tl",
  "target_lang": "zh",
  "source_text": "Ma'am/Sir, anong oras po ba dapat sunduin si kuya mamaya sa paaralan?",
  "target_text": "您好，请问今天下午几点去学校接哥哥？",
  "referenced_entries": ["fkb_0310"],
  "level": "hard_standard",
  "confirm_strength": "option",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```

### Example 2

Input: Helper shorthand (tl): "pwede po bang gamitin ang washing machine para sa damit ng baby?"; retrieved entry fkb_0221 (baby laundry handled separately, preference); recipient language zh.

Output:

```json
{
  "draft_id": "d_tl_c2",
  "event_type": "clarification",
  "source_lang": "tl",
  "target_lang": "zh",
  "source_text": "Ma'am/Sir, pwede po bang gamitin ang washing machine para sa damit ng baby, o kailangan pong hiwalay na hugasan?",
  "target_text": "您好，请问宝宝的衣服可以用洗衣机洗，还是需要单独手洗？",
  "referenced_entries": ["fkb_0221"],
  "level": "preference",
  "confirm_strength": "option",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```
