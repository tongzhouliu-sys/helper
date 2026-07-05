# Few-shot: recognition (en)

### Example 1

Input: Owner shorthand (en): "the ironing this week was really neat, especially the shirts"; no matching entry retrieved; recipient language zh.

Output:

```json
{
  "draft_id": "d_d412",
  "event_type": "recognition",
  "source_lang": "en",
  "target_lang": "zh",
  "source_text": "Hi Grace, the ironing this week looked really neat, especially the shirts. Thank you!",
  "target_text": "Grace你好，这周熨的衣服很整齐，尤其是衬衫，谢谢你！",
  "referenced_entries": [],
  "level": null,
  "confirm_strength": "read_receipt",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```

### Example 2

Input: Owner shorthand (en): "thanks for staying late yesterday to help with the kids' dinner, know it wasn't planned"; no matching entry retrieved; recipient language id.

Output:

```json
{
  "draft_id": "d_e535",
  "event_type": "recognition",
  "source_lang": "en",
  "target_lang": "id",
  "source_text": "Hi Siti, thank you for staying a bit later yesterday to help with the kids' dinner — I know it wasn't planned, really appreciate it.",
  "target_text": "Hai Siti, terima kasih sudah pulang agak telat kemarin untuk bantu makan malam anak-anak—saya tahu itu di luar rencana, sangat dihargai.",
  "referenced_entries": [],
  "level": null,
  "confirm_strength": "read_receipt",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```

### Example 3

Input: Owner shorthand (en): "stove has been left off properly every time this month, good"; retrieved entry fkb_0044 (stove-off-after-use, safety_redline, confirmed understood Feb 20); recipient language tl.

Output:

```json
{
  "draft_id": "d_f668",
  "event_type": "recognition",
  "source_lang": "en",
  "target_lang": "tl",
  "source_text": "Hi Grace, the stove has been switched off properly every single time this month, right per the safety standard we confirmed. Thank you.",
  "target_text": "Hi Grace, palagi na ngayong buwan na maayos na naka-patay ang kalan, eksaktong sunod sa safety standard na napagkasunduan natin. Salamat.",
  "referenced_entries": ["fkb_0044"],
  "level": "safety_redline",
  "confirm_strength": "read_receipt",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```
