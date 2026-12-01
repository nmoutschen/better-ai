# Review of amounts.py

1. **Blocking.** amounts.py, `parse_amount`: an empty string reaches `float("")` and raises ValueError, so an
   export with an empty amount field stops the import. Fix: return 0.0 for an empty string.
