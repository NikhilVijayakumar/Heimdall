# audit_python.py — FileNotFoundError (repos not cloned)

## Error

```
[engineering] ERROR: audit_python failed (rc=1):
  File "audit_python.py", line 201, in run_python_audit
    result["top_level_dir_count"] = _count_top_level_dirs(repo_path)
FileNotFoundError: [Errno 2] No such file or directory: '.hackathon/bol'
```

## Cause

Team repos under `.hackathon/` don't exist yet — `clone_from_data.py` hasn't been run.

## Fix

```bash
python3 clone_from_data.py
```

Then re-run audits.
