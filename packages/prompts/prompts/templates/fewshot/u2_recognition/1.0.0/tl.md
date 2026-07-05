# Few-shot: recognition (tl)

### Example 1 (helper-initiated appreciation, Tagalog → Chinese)

Input: Helper shorthand (tl): "salamat po sa pag-aayos ng bagong kwarto ko, malaking tulong"; recipient language zh.

Output:

```json
{
  "draft_id": "d_tl_r1",
  "event_type": "recognition",
  "source_lang": "tl",
  "target_lang": "zh",
  "source_text": "Maraming salamat po sa pag-aayos ng bago kong kwarto — malaking tulong po ito sa akin.",
  "target_text": "非常感谢您安排好我的新房间，这对我帮助很大。",
  "referenced_entries": [],
  "level": null,
  "confirm_strength": "read_receipt",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```

### Example 2 (owner-initiated, Chinese → Tagalog target)

Input: Owner shorthand (zh): "这周厨房收拾得很干净，做得好"; recipient language tl.

Output:

```json
{
  "draft_id": "d_tl_r2",
  "event_type": "recognition",
  "source_lang": "zh",
  "target_lang": "tl",
  "source_text": "这周厨房收拾得很干净，做得很好，谢谢你的用心。",
  "target_text": "Napakalinis ng kusina ngayong linggo, magaling ang pagkakagawa mo. Salamat sa iyong pagsisikap.",
  "referenced_entries": [],
  "level": null,
  "confirm_strength": "read_receipt",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```
