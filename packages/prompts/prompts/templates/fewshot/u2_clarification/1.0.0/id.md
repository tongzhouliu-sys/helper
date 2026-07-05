# Few-shot: clarification (id)

### Example 1 (helper asks a question, Indonesian → Chinese)

Input: Helper shorthand (id): "jam berapa harus menjemput kakak nanti di sekolah?"; retrieved entry fkb_0310 (school pickup schedule, hard_standard); recipient language zh.

Output:

```json
{
  "draft_id": "d_id_c1",
  "event_type": "clarification",
  "source_lang": "id",
  "target_lang": "zh",
  "source_text": "Permisi, jam berapa saya harus menjemput kakak di sekolah nanti sore?",
  "target_text": "您好，请问今天下午几点去学校接哥哥？",
  "referenced_entries": ["fkb_0310"],
  "level": "hard_standard",
  "confirm_strength": "option",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```

### Example 2

Input: Helper shorthand (id): "boleh pakai mesin cuci untuk baju bayi?"; retrieved entry fkb_0221 (baby laundry handled separately, preference); recipient language zh.

Output:

```json
{
  "draft_id": "d_id_c2",
  "event_type": "clarification",
  "source_lang": "id",
  "target_lang": "zh",
  "source_text": "Permisi, apakah boleh mencuci baju bayi dengan mesin cuci, atau harus dicuci terpisah dengan tangan?",
  "target_text": "您好，请问宝宝的衣服可以用洗衣机洗，还是需要单独手洗？",
  "referenced_entries": ["fkb_0221"],
  "level": "preference",
  "confirm_strength": "option",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```
