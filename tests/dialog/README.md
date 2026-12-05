# Disposable dialog-storage helper checks

From the Betawise repository root:

```sh
python3 tests/dialog/check.py
python3 applets/BrainWise/tests/switching.py
```

The first command builds a tiny current-SDK applet and executes the production
BorrowForegroundStorage helper on the three hash-pinned original ROMs through the
shared disposable ROM runner. Calls run with interrupts masked. It does not claim native
foreground switching, UI acceptance, or saved-session compatibility by itself.
The second command separately exercises real native switches on Neo 3.15.

Result 2026-12-05: Neo 3.01 returns 3ED6/896, Neo 3.15 returns 3F10/896;
AS3000 returns 3E7E/896. Item count is left zero, reacquisition returns the
same region, client writes fit the documented extent and SP is restored.
The helper adds no applet RAM state and reads no fixed RAM table address.
The ordinary builder itself can change other firmware working variables;
only the returned byte span is available to the caller.

Native switching integration is documented by the BrainWise applet tests.
