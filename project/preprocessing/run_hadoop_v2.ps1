# Hadoop 전처리 v2 실행 스크립트
# 사용법: .\run_hadoop_v2.ps1 -Job 1   (1 → 2 → 3 → 4 순서로 실행)
#   Job 1: 공통 스키마 표준화        input/00_gold_raw.jsonl     → output/01_standardized.jsonl
#   Job 2: 수분·건물기준·라벨·판정   01_standardized.jsonl       → output/02_preprocessed.jsonl
#   Job 3: 용량 변형 중복 정리       02_preprocessed.jsonl       → output/03_dedup.jsonl
#   Job 4: 선별 + 추가 출처 합치기   03_dedup.jsonl + input/additional_sources.csv → output/model_dataset.csv
param(
  [int]$Job = 1,
  [string]$Container = "hdfs-windows-lab-hdfs1-1"
)
$ErrorActionPreference = "Stop"
$Project = Split-Path -Parent $PSCommandPath
$HdfsRoot = "/user/hadoop/lab/dog-food-v2"
$Work = "/tmp/dogfood_v2"

if (-not (docker ps --format '{{.Names}}' | Select-String -SimpleMatch $Container)) {
  throw "Hadoop container '$Container' is not running."
}
docker exec $Container bash -lc "rm -rf $Work && mkdir -p $Work && chmod 777 $Work"
docker cp (Join-Path $Project 'scripts') "$Container`:$Work/scripts"
docker exec $Container bash -lc "chmod -R a+rX $Work"

switch ($Job) {
  1 {
    docker cp (Join-Path $Project 'input\00_gold_raw.jsonl') "$Container`:$Work/00_gold_raw.jsonl"
    docker exec $Container bash -lc "chmod a+r $Work/00_gold_raw.jsonl"
    $script = @"
set -e
cd $Work
hdfs dfs -mkdir -p $HdfsRoot/input
hdfs dfs -put -f 00_gold_raw.jsonl $HdfsRoot/input/
hdfs dfs -rm -r -f $HdfsRoot/01-standardized
STREAMING=`$(ls /opt/hadoop/share/hadoop/tools/lib/hadoop-streaming-*.jar)
hadoop jar "`$STREAMING" \
  -D mapreduce.job.name=dogfood-v2-job1-standardize \
  -D mapreduce.job.reduces=2 \
  -files scripts/standardize.py \
  -mapper 'python3 standardize.py map' \
  -reducer 'python3 standardize.py reduce' \
  -input $HdfsRoot/input/00_gold_raw.jsonl \
  -output $HdfsRoot/01-standardized 2>&1 | tee job1.log
hdfs dfs -ls $HdfsRoot/01-standardized
hdfs dfs -getmerge $HdfsRoot/01-standardized $Work/01_standardized.jsonl
"@
    docker exec -u hadoop $Container bash -lc $script
    if ($LASTEXITCODE -ne 0) { throw "Job 1 failed." }
    New-Item -ItemType Directory -Force (Join-Path $Project 'output') | Out-Null
    docker cp "$Container`:$Work/01_standardized.jsonl" (Join-Path $Project 'output\01_standardized.jsonl')
    docker cp "$Container`:$Work/job1.log" (Join-Path $Project 'output\job1_hadoop.log')
    Write-Host "Job 1 done: output\01_standardized.jsonl, output\job1_hadoop.log"
  }
  2 {
    docker cp (Join-Path $Project 'reference') "$Container`:$Work/reference"
    docker exec $Container bash -lc "chmod -R a+rX $Work"
    $script = @"
set -e
cd $Work
hdfs dfs -test -e $HdfsRoot/01-standardized/_SUCCESS
hdfs dfs -rm -r -f $HdfsRoot/02-preprocessed
STREAMING=`$(ls /opt/hadoop/share/hadoop/tools/lib/hadoop-streaming-*.jar)
hadoop jar "`$STREAMING" \
  -D mapreduce.job.name=dogfood-v2-job2-nutrition-label \
  -D mapreduce.job.reduces=2 \
  -files scripts/nutrition_label.py,reference/category_dictionary_v2.csv \
  -mapper 'python3 nutrition_label.py map' \
  -reducer 'python3 nutrition_label.py reduce' \
  -input $HdfsRoot/01-standardized \
  -output $HdfsRoot/02-preprocessed 2>&1 | tee job2.log
hdfs dfs -ls $HdfsRoot/02-preprocessed
hdfs dfs -getmerge $HdfsRoot/02-preprocessed $Work/02_preprocessed.jsonl
"@
    docker exec -u hadoop $Container bash -lc $script
    if ($LASTEXITCODE -ne 0) { throw "Job 2 failed." }
    docker cp "$Container`:$Work/02_preprocessed.jsonl" (Join-Path $Project 'output\02_preprocessed.jsonl')
    docker cp "$Container`:$Work/job2.log" (Join-Path $Project 'output\job2_hadoop.log')
    Write-Host "Job 2 done: output\02_preprocessed.jsonl, output\job2_hadoop.log"
  }
  3 {
    $script = @"
set -e
cd $Work
hdfs dfs -test -e $HdfsRoot/02-preprocessed/_SUCCESS
hdfs dfs -rm -r -f $HdfsRoot/03-dedup
STREAMING=`$(ls /opt/hadoop/share/hadoop/tools/lib/hadoop-streaming-*.jar)
hadoop jar "`$STREAMING" \
  -D mapreduce.job.name=dogfood-v2-job3-dedup-variants \
  -D mapreduce.job.reduces=2 \
  -files scripts/dedup_variants.py \
  -mapper 'python3 dedup_variants.py map' \
  -reducer 'python3 dedup_variants.py reduce' \
  -input $HdfsRoot/02-preprocessed \
  -output $HdfsRoot/03-dedup 2>&1 | tee job3.log
hdfs dfs -ls $HdfsRoot/03-dedup
hdfs dfs -getmerge $HdfsRoot/03-dedup $Work/03_dedup.jsonl
"@
    docker exec -u hadoop $Container bash -lc $script
    if ($LASTEXITCODE -ne 0) { throw "Job 3 failed." }
    docker cp "$Container`:$Work/03_dedup.jsonl" (Join-Path $Project 'output\03_dedup.jsonl')
    docker cp "$Container`:$Work/job3.log" (Join-Path $Project 'output\job3_hadoop.log')
    Write-Host "Job 3 done: output\03_dedup.jsonl, output\job3_hadoop.log"
  }
  4 {
    docker cp (Join-Path $Project 'input\additional_sources.csv') "$Container`:$Work/additional_sources.csv"
    docker exec $Container bash -lc "chmod a+r $Work/additional_sources.csv"
    $script = @"
set -e
cd $Work
hdfs dfs -test -e $HdfsRoot/03-dedup/_SUCCESS
hdfs dfs -put -f additional_sources.csv $HdfsRoot/input/
hdfs dfs -rm -r -f $HdfsRoot/04-model-dataset
STREAMING=`$(ls /opt/hadoop/share/hadoop/tools/lib/hadoop-streaming-*.jar)
hadoop jar "`$STREAMING" \
  -D mapreduce.job.name=dogfood-v2-job4-select-merge \
  -D mapreduce.job.reduces=2 \
  -files scripts/select_dataset.py \
  -mapper 'python3 select_dataset.py map' \
  -reducer 'python3 select_dataset.py reduce' \
  -input $HdfsRoot/03-dedup \
  -input $HdfsRoot/input/additional_sources.csv \
  -output $HdfsRoot/04-model-dataset 2>&1 | tee job4.log
hdfs dfs -ls $HdfsRoot/04-model-dataset
hdfs dfs -getmerge $HdfsRoot/04-model-dataset $Work/04_job4_output.tsv
"@
    docker exec -u hadoop $Container bash -lc $script
    if ($LASTEXITCODE -ne 0) { throw "Job 4 failed." }
    docker cp "$Container`:$Work/04_job4_output.tsv" (Join-Path $Project 'output\04_job4_output.tsv')
    docker cp "$Container`:$Work/job4.log" (Join-Path $Project 'output\job4_hadoop.log')
    python (Join-Path $Project 'scripts\build_csv.py') (Join-Path $Project 'output\04_job4_output.tsv') (Join-Path $Project 'output')
    if ($LASTEXITCODE -ne 0) { throw "CSV build failed." }
    Write-Host "Job 4 done: output\model_dataset.csv"
  }
  default { throw "Job $Job is not implemented yet." }
}
