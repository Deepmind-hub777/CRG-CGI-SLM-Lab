# Multimodal Visual Inspection Checklist (4 Physical Dimensions)

Treat real-device screenshots and screen recordings as the sole visual truth seen by external users. Never write vague aesthetic impressions. Start every visual assertion with `【实看】` and end with an exact spatial or component anchor (example: `[Screenshot 1 · top-right status badge]`).

## Four Physical Visibility Dimensions

1. **Clipping and Overlap (`裁切与重叠`)**
   - Are labels, titles, or numbers truncated mid-character or abnormally ellipsized by their containers?
   - Do text elements, icons, badges, borders, or floating panels collide or occlude one another at the pixel level?

2. **On-Device Legibility (`真机字号可读性`)**
   - Do secondary captions, footnotes, map legends, and micro-badges remain readable at the actual target viewport scale (mobile and tablet)?

3. **In-Screen Symbol Consistency (`同屏符号一致性`)**
   - Do icon stroke weights, corner radii, fill styles (outline vs. solid), and bilingual typography remain consistent within the same screen?

4. **Functional Contrast (`功能性对比度`)**
   - Is foreground text or iconography clearly legible against its background color? Judge strictly functional legibility, never subjective visual taste.

## Red-Line Discipline

- **Diagnose Only, Never Prescribe (`只指病灶、不开药方`)**: Report exact failure coordinates and observable phenomena only. Never output CSS tweaks, layout rewrites, or frontend patch code unless the user explicitly asks for fixes.
