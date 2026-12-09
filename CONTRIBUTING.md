# Contributing to Delta Exchange Crypto Trading Skills

Thank you for considering contributing! This project is a suite of trading skills for Delta Exchange perpetual futures.

## Code of Conduct

- Be respectful and constructive
- No financial advice in discussions
- Focus on code quality, safety, and usability

## How to Contribute

### Reporting Issues

1. Check existing issues first
2. Use the issue template
3. Include: Python version, skill name, steps to reproduce, expected vs actual

### Pull Requests

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/amazing-feature`
3. Make your changes
4. Run tests: `python -m py_compile skills/delta_client.py && for f in skills/crypto-*/*.py; do python -m py_compile "$f"; done`
5. Commit with conventional commits: `feat: add new scanner setup`
6. Push and open PR

### Adding a New Skill

1. Create directory: `skills/crypto-newskill/`
2. Add `SKILL.md` (follow existing format)
3. Add `newskill.py` with CLI (argparse)
4. Use `delta_client` for Delta Exchange API
5. Read/write `trader/` and `trader/state/` JSON files
6. Add to README.md skills table
7. Add example config to `trader/config.example.json` if needed

### Coding Standards

- Python 3.8+
- Standard library only (no external deps)
- Type hints where helpful
- Error handling with clear messages
- No API keys in code (use config.json)
- All prices marked as unofficial/delayed

### Safety Requirements

Every skill must:
- Default to paper trading (`"paper": true`)
- Never place orders without explicit user confirmation
- Never store API keys in code or chat
- Mark free data as unofficial
- Never promise returns or profits
- Exits never blocked by risk limits

## Skill Specification Format (SKILL.md)

Each skill must have a `SKILL.md` with:

```markdown
---
name: skill-name
description: One-line description for slash command
argument-hint: "[args]"
---

# skill-name

Description paragraph...

## Quick Reference
```bash
python3 "${CLAUDE_SKILL_DIR}/script.py" command [options]
```

## What it reads/writes

| file | purpose |
|------|---------|

## Rules

- Rule 1
- Rule 2

## Safety

Standard safety boilerplate...
```

## Testing

Before submitting:
```bash
# Syntax check
python -m py_compile skills/delta_client.py
for f in skills/crypto-*/*.py; do python -m py_compile "$f"; done

# Import test
python -c "import sys; sys.path.insert(0, 'skills'); from delta_client import DeltaClient"

# Run skill help
python3 skills/crypto-newskill/newskill.py --help
```

## Documentation

Update relevant docs in `docs/` for any user-facing changes.

## Release Process

1. Update CHANGELOG.md
2. Tag release: `git tag v1.0.0`
3. Push tags: `git push origin --tags`
4. GitHub Actions will validate

## Questions?

Open a discussion or issue. Remember: this is educational tooling, not financial advice.