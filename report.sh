#!/usr/bin/env bash

rm *.pdf

for f in cold warm hot; do
	for m in ryzen xeon xeon2 azure-1b azure-2; do
		python3 benchmark_report.py --rows io,workers,machine,did,ios,iorder,order,values --columns branch,prefetch,iomethod,ioworkers,eic --baseline branch=master --aggregate time_${f} $m.csv $m-$f.pdf
	done
done
