# Current public checks

The integration overlay updates two sources. Earlier case plans and the original eight pins stay frozen. Use a fresh extraction and setup. Reopen older saved runs with their original edition.

* Buyer uses `examples.reviewer_exercise.exercise` directly. With offer and target B, enter “For offer B, I need RAM at least 31 GB”, quote “RAM at least 31 GB”, amount 31. B moves from 8 to 31 and fails at 24 GB. Append “. Cancel that request.” to the statement alone. The proposal is held, both minima stay 8. In both Buyer JSON files A reports 12 GB and the separate 7,120 IDR quote has an unknown other charge.
* Applicant uses `examples.reviewer.review` on the harness record. Keep 7,310 principal, 7,030 need, 8,370 income, 3,140 living costs, 1,580 payment and zero reserve. Fee 480 and obligations 1,320 give 6,830 net, 200 missing and 2,330 monthly left. Fee 80 and obligations 3,990 give 7,230 net, 200 surplus and 340 monthly short. Worksheet JSON keeps the signed gap (need minus net), signed residual and no approval. A blank fee is invalid. Blank worksheet obligations withhold evidence.
* Open correction comparison launches the public Handler on its own example. Both entries are required. Changing either withdraws the comparison. The original quote remains fixed. This is separate from the worksheet’s stale fee digest check. No lender decision or shared application state.

Run `python3 -B -m unittest discover -s tests -k CurrentPublic` after setup. The public suite guards now require 31 buyer and 18 applicant tests.
