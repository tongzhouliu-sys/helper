# Few-shot: issue_request (en)

### Example 1

Input: Owner shorthand (en): "bathroom mirror still has spots, redo per standard"; retrieved entry fkb_0201 (bathroom surfaces standard, hard_standard, confirmed understood Jul 3); recipient language zh.

Output:

```json
{
  "draft_id": "d_2b91",
  "event_type": "issue_request",
  "source_lang": "en",
  "target_lang": "zh",
  "source_text": "Hi Grace, the bathroom mirror still has water spots — could you wipe it again per the surface standard we confirmed? Thanks.",
  "target_text": "Grace你好，浴室镜子上还有水渍，麻烦按我们确认过的台面标准再擦一次，谢谢。",
  "referenced_entries": ["fkb_0201"],
  "level": "hard_standard",
  "confirm_strength": "option",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```

### Example 2 (F2: helper-initiated)

Input: Helper shorthand (en, ASR-transcribed and self-confirmed): "baby formula is almost out, only enough for two more days, need you to arrange buying more"; no matching entry retrieved; recipient language zh.

Output:

```json
{
  "draft_id": "d_3f68",
  "event_type": "issue_request",
  "source_lang": "en",
  "target_lang": "zh",
  "source_text": "Hi, just a heads up — the baby formula is almost finished, only enough for about two more days. Could you arrange to buy more soon?",
  "target_text": "您好，提醒一下，宝宝的奶粉快用完了，大概只够再用两天，麻烦您尽快安排购买，谢谢。",
  "referenced_entries": [],
  "level": null,
  "confirm_strength": "option",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```

### Example 3

Input: Owner shorthand (en): "saw the stove left on again after cooking, this is the second time"; retrieved entry fkb_0044 (stove-off-after-use, safety_redline, confirmed understood Feb 20); recipient language tl.

Output:

```json
{
  "draft_id": "d_1d77",
  "event_type": "issue_request",
  "source_lang": "en",
  "target_lang": "tl",
  "source_text": "Hi Grace, I noticed the stove was left on again after cooking. Please remember the safety standard we confirmed — always double-check the stove is off before leaving the kitchen. Thanks.",
  "target_text": "Hi Grace, napansin ko na naiwan ulit nakabukas ang kalan pagkatapos magluto. Paalala lang sa safety standard na napagkasunduan natin—laging siguraduhing patay na ang kalan bago umalis ng kusina. Salamat.",
  "referenced_entries": ["fkb_0044"],
  "level": "safety_redline",
  "confirm_strength": "scenario",
  "tone_flags": [],
  "reused_frozen_translation": false
}
```
