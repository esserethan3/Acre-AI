# Production

## What a scene carries

Each bore's production as the wells store builds it from the Commission's Production Data Query dump (January 1993
to the dump's latest month, 2026-08 for the store read here), months flagged filed only:

- basis: "well" (a lease or gas well with one bore: that bore's own production) or "lease of N wells" (the lease's,
  shared by its wells, never split here); a total of several leases says how many;
- cumulative oil, gas, condensate and casinghead gas; the first 6, 12 and 24 months; the last 12; the peak month;
  months on file; the first year's filed and producing months.

## Rules the viewer keeps

- A lease's oil is shown as the lease's, marked shared, and is never divided among its wells or copied to each as
  its own: the production view draws a shared lease's bar in a muted colour, and a colouring by production says to
  compare like with like.
- Per 1,000 lateral feet is computed only on a "well" basis.
- No daily figure is derived from monthly records.
- No estimated ultimate recovery is shown; decline fits, when the monthly series are added, will carry their fit,
  their assumptions and the words "not reserves".

## Not yet built

Monthly series per lease and gas well (the dump is held on this machine: `data/water/raw/rrc_pdq/PDQ_DSV.zip`),
decline fits (exponential, hyperbolic, harmonic, modified hyperbolic), normalized curves, production by operator
(needs the P-5 number, held in the same dump), and allocation between a lease's wells (to be done only with the
method stated and the lease total reconciled). See FEATURE_MATRIX.md.
