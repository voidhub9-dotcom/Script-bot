"""Test the pure Discord failure classifier without optional discord dependency."""
import ast
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / 'discord_app.py'
root = ast.parse(SOURCE.read_text())
fn = next(node for node in root.body if isinstance(node, ast.FunctionDef) and node.name == '_failure_explanation')
ns = {'_FAILURE_HINTS': {'generate': 'Retry'}}
exec(compile(ast.Module(body=[fn], type_ignores=[]), str(SOURCE), 'exec'), ns)
classify = ns['_failure_explanation']


def test_empty_shell_explanation():
    explanation, next_step = classify('generate', [
        'request fulfillment: no implemented gameplay utility; Snowy settings/unload-only shell is not deliverable',
        'repair stalled: model kept returning an empty or nonfunctional utility',
    ])
    assert 'before live verification' in explanation
    assert 'one specific' in next_step
    assert 'Do not repeatedly' in next_step


def test_rate_limit_still_distinct():
    explanation, _ = classify('generate', ['ProviderRateLimited: 429 upstream'])
    assert 'rate-limited' in explanation


def test_other_failure_unchanged():
    explanation, _ = classify('generate', ['startup crash'])
    assert 'live check' in explanation
