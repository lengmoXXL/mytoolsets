- List deleted but still open files (link count < 1), e.g. to find disk space not yet freed:

`sudo lsof +L1`