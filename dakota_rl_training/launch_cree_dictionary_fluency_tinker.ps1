# Launch Cree1865 dictionary-grounded fluency RL training on Thinking Machines / Tinker.

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path $MyInvocation.MyCommand.Path
$RootDir = Resolve-Path "$ScriptDir\.."
Set-Location $RootDir

function Import-EnvFile {
    param([string]$Path)

    if (-not (Test-Path -LiteralPath $Path)) {
        return
    }

    Get-Content -LiteralPath $Path | ForEach-Object {
        $line = $_.Trim()
        if (-not $line -or $line.StartsWith("#") -or -not $line.Contains("=")) {
            return
        }

        $parts = $line -split "=", 2
        $name = $parts[0].Trim()
        $value = $parts[1].Trim()
        if (($value.StartsWith('"') -and $value.EndsWith('"')) -or ($value.StartsWith("'") -and $value.EndsWith("'"))) {
            $value = $value.Substring(1, $value.Length - 2)
        }

        if ($name -in @("TINKER_API_KEY", "WANDB_API_KEY", "WANDB_API") -and -not [Environment]::GetEnvironmentVariable($name, "Process")) {
            [Environment]::SetEnvironmentVariable($name, $value, "Process")
        }
    }
}

@(
    "$RootDir\.env",
    "C:\Users\chris\Dakota1890\.env",
    "C:\Users\chris\Daily\.env",
    "C:\Users\chris\OneDrive\Documents\LifeManager\Daily\.env"
) | ForEach-Object { Import-EnvFile $_ }

if (-not $env:WANDB_API_KEY -and $env:WANDB_API) {
    $env:WANDB_API_KEY = $env:WANDB_API
}

Remove-Item Env:\WANDB_RUN_ID -ErrorAction SilentlyContinue
Remove-Item Env:\WANDB_RESUME -ErrorAction SilentlyContinue

$env:WANDB_PROJECT = "thinking-machines-qwen3-30b"
$env:WANDB_NAME = "cree1865-dictionary-grounded-fluency-v1"
$env:WANDB_MODE = "online"

python scripts\cree\create_cree_dictionary_fluency_tasks.py `
  --qa-input data\cree_goal_run_20260624_full_dictionary\training_datasets\qa_pairs_all.jsonl `
  --rules-path data\cree_grammar_frontmatter_full_20260626\rl_training_rules\all_rl_rules.json `
  --output-dir dakota_rl_training\datasets `
  --eval-fraction 0.1

python dakota_rl_training\tinker_train.py `
  --rubric-name cree_fluency `
  --dataset-path dakota_rl_training\datasets\cree_fluency_tasks_train.jsonl `
  --eval-path dakota_rl_training\datasets\cree_fluency_tasks_eval.jsonl `
  --log-path dakota_rl_training\outputs\cree1865_dictionary_grounded_fluency_v1 `
  --wandb-project thinking-machines-qwen3-30b `
  --wandb-name cree1865-dictionary-grounded-fluency-v1 `
  --model-name Qwen/Qwen3-30B-A3B-Instruct-2507 `
  --batch-size 16 `
  --group-size 8 `
  --max-steps 800 `
  --no-shuffle `
  --max-tokens 256 `
  --temperature 0.85 `
  --learning-rate 3e-5 `
  --lora-rank 32 `
  --loss-fn importance_sampling `
  --eval-every 20 `
  --save-every 20 `
  --ledger-csv wandb_analysis\reward_ledger_cree_dictionary_grounded_fluency_v1.csv `
  --sync-metrics-to-wandb
