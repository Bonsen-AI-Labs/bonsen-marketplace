Layout and formulas for the Rulebook Sheet, a spreadsheet in the review format (see the `gl-coding` skill). Every result is a visible formula, so when someone edits a rule or a bill, the lines recode at once. Where the formulas say `In software`, the Rules tab's Status dropdown is `Auto`, `Review`, `In software`.

# The Rulebook Sheet

One spreadsheet with five tabs.

### Tabs

**1. Transactions**
- Rows 2–6: counts (formulas in "Counts" below).
- Row 8: headers. Lines start at row 9. Freeze through row 8.
- Columns: A Date | B Description | C Amount | D In / Out | E Paid from | F Bill | G Claude's account | H Status | I Rule | J Why | K Final account | L Approved | M Accountant's account | N Match?
- M and N are only for the proof step (Step 2b). Leave them blank in real use.
- You fill A–E. C is always positive; D is `in` or `out`. E is the bank or card account name.
- F–J are formulas. Never type over G; the accountant uses K (dropdown of the Accounts tab plus HOLD).
- L is a checkbox, for Review lines only. Auto lines post without it.

**2. Rules** (from row 2)
- Columns: A Rule | B Priority | C Test | D Text | E In / Out | F Amount from | G Amount to | H Weekday | I Account | J Status | K Note | L Account OK?
- J is a dropdown: `Auto`, `Review`, `In software`.
- C is a dropdown: `contains` or `pattern`. Use `contains` almost always. `pattern` allows `A|B` for "A or B".
- E is a dropdown: `in`, `out`, `any`.
- Blank test columns mean "any". Lowest priority number wins; ties go to the higher row.
- H takes day names like `Sat|Sun`.

**3. Bills** (from row 2)
- Columns: A Bill no | B Vendor | C Bill date | D Due date | E Amount | F Account on bill | G Shows on bank as | H TDS deducted
- H is blank unless tax is held back from the payment.

**4. Settings**
- B2: account for "not sure" lines. B3: review limit. B4: the Accounts Payable account's exact name.

**5. Accounts**
- Column A, from row 2: every account name in the chart.

Also a short **How it works** tab: five or six plain sentences for the accountant.

### Formulas (row 9, copy down)

**F Bill**
```
=IF($D9<>"out","",LET(hit,(Bills!$G$2:$G$100<>"")*ISNUMBER(SEARCH(Bills!$G$2:$G$100,$B9)),amt,((ABS(Bills!$E$2:$E$100-$C9)<0.01)+(ABS(Bills!$E$2:$E$100-Bills!$H$2:$H$100-$C9)<0.01)>0),exact,IFERROR(INDEX(Bills!$A$2:$A$100,MATCH(1,hit*amt,0)),""),near,IFERROR(INDEX(Bills!$A$2:$A$100,MATCH(1,hit,0)),""),IF(exact<>"",exact,IF(near<>"","Near: "&near,""))))
```

**I Rule**
```
=LET(t,$B9&"",op,Rules!$C$2:$C$100,v,Rules!$D$2:$D$100,tx,IFERROR(IF(op="pattern",REGEXMATCH(t,"(?i)"&v),ISNUMBER(SEARCH(v,t))),FALSE),ok,(Rules!$A$2:$A$100<>"")*(v<>"")*tx*((Rules!$E$2:$E$100="any")+(Rules!$E$2:$E$100="")+(Rules!$E$2:$E$100=$D9)>0)*((Rules!$F$2:$F$100="")+($C9>=Rules!$F$2:$F$100)>0)*((Rules!$G$2:$G$100="")+($C9<=Rules!$G$2:$G$100)>0)*((Rules!$H$2:$H$100="")+IFERROR(REGEXMATCH(TEXT($A9,"ddd"),"(?i)^("&Rules!$H$2:$H$100&")$"),FALSE)>0),key,Rules!$B$2:$B$100*1000+ROW(Rules!$A$2:$A$100),best,MIN(IF(ok,key,1E+12)),IF(best=1E+12,"",INDEX(Rules!$A$2:$A$100,MATCH(best,key,0))))
```

**G Claude's account**
```
=IF($F9="",IF($I9="",Settings!$B$2,XLOOKUP($I9,Rules!$A$2:$A$100,Rules!$I$2:$I$100)),IF(LEFT($F9,5)="Near:",Settings!$B$2,Settings!$B$4))
```

**H Status**
```
=IF($F9<>"",IF(LEFT($F9,5)="Near:","Review","Match bill"),IF($I9="","Review",LET(s,XLOOKUP($I9,Rules!$A$2:$A$100,Rules!$J$2:$J$100),IF(s="In software",s,IF(AND(s="Auto",OR(Settings!$B$3="",$C9<=Settings!$B$3)),"Auto","Review")))))
```

**J Why**
```
=IF(LEFT($F9,5)="Near:","Bill "&MID($F9,7,99)&" is "&TEXT(XLOOKUP(MID($F9,7,99),Bills!$A$2:$A$100,Bills!$E$2:$E$100),"#,##0.00")&" but the bank paid "&TEXT($C9,"#,##0.00")&". Check before matching.",IF($F9<>"","Pays bill "&$F9&" from "&XLOOKUP($F9,Bills!$A$2:$A$100,Bills!$B$2:$B$100)&". Match it to the bill."&IF($I9<>""," Without this check, rule "&$I9&" would book it to "&XLOOKUP($I9,Rules!$A$2:$A$100,Rules!$I$2:$I$100)&" a second time.",""),IF($I9="","No rule matched: needs judgement",XLOOKUP($I9,Rules!$A$2:$A$100,Rules!$K$2:$K$100,"")&IF(AND(Settings!$B$3<>"",$C9>Settings!$B$3)," | Over review limit",""))))
```

**N Match?** (proof step only)
```
=IF($M9="","",IF(IF($K9="",$G9,$K9)=$M9,"Yes","No"))
```

**Rules L Account OK?** (row 2, copy down)
```
=IF(I2="","",IF(COUNTIF(Accounts!$A$2:$A$300,I2)>0,"OK","Not in chart"))
```

### Counts (Transactions tab)
- Lines: `=COUNTA(A9:A1000)`
- Match bill: `=COUNTIF(H9:H1000,"Match bill")`
- Auto: `=COUNTIF(H9:H1000,"Auto")`
- Review: `=COUNTIF(H9:H1000,"Review")`
- In software: `=COUNTIF(H9:H1000,"In software")`
- Will post: `=COUNTIFS(H9:H1000,"Auto",K9:K1000,"<>HOLD")+COUNTIFS(H9:H1000,"Review",L9:L1000,TRUE,K9:K1000,"<>HOLD")`
- Match rate, all lines (proof step): `=IFERROR(COUNTIF(N9:N1000,"Yes")/COUNTIF(N9:N1000,"?*"),"")`
- Match rate, Auto lines (proof step): `=IFERROR(COUNTIFS(H9:H1000,"Auto",N9:N1000,"Yes")/COUNTIFS(H9:H1000,"Auto",N9:N1000,"?*"),"")`
- Put the two match rates beside the counts (for example in G2:H3), formatted as %.

### Notes
- When you write your own suggestion into G and J on a "No rule matched" line, you replace those two formulas on that row only. Keep H as Review.
- Write the row 9 formulas once, then copy F9:J9 down (and N9 in the proof step) with one range write (the formulas use relative row references). This is quicker than writing every row.
- Text in `contains` is plain: `UBER`, `AMAZON MKTPL`, `STUDIO NORTE`. No quotes needed. `*` means "anything here", so `GOOGLE *ADS` still works.