# Few-shot: recognition (id)

### Example 1 (helper-initiated appreciation, Indonesian → Chinese)

Input: Helper shorthand (id): "terima kasih sudah menyiapkan kamar baru saya, sangat membantu"; recipient language zh.

Output:

```json
{
  "draft_id": "d_id_r1",
  "event_type": "recognition",
  "source_lang": "id",
  "target_lang": "zh",
  "source_text": "Terima kasih banyak sudah menyiapkan kamar baru saya — ini sangat membantu saya.",
  "target_text": "非常感谢您安排好我的新房间，这对我帮助很大。",
  "referenced_entries": [],
  "level": null,
  "confirm_strength": "read_receipt",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```

### Example 2 (owner-initiated, Chinese → Indonesian target)

Input: Owner shorthand (zh): "这周厨房收拾得很干净，做得好"; recipient language id.

Output:

```json
{
  "draft_id": "d_id_r2",
  "event_type": "recognition",
  "source_lang": "zh",
  "target_lang": "id",
  "source_text": "这周厨房收拾得很干净，做得很好，谢谢你的用心。",
  "target_text": "Dapur sangat bersih minggu ini, kerja yang bagus. Terima kasih atas ketelitianmu.",
  "referenced_entries": [],
  "level": null,
  "confirm_strength": "read_receipt",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```
