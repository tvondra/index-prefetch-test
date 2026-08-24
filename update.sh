#!/usr/bin/env bash

scp ryzen:/mnt/data/index-prefetch-test-20260811/20260812-175501/results.csv ./ryzen.csv
scp xeon:/mnt/data/index-prefetch-test-20260811/20260812-175716/results.csv ./xeon.csv
scp xeon:/mnt/data/index-prefetch-test-20260811/20260822-195841/results.csv ./xeon2.csv
scp azure-tpch-1:/mnt/data/index-prefetch-test-20260811/20260812-155729/results.csv azure-1.csv
scp azure-tpch-1:/mnt/data/index-prefetch-test-20260811/20260816-131454/results.csv azure-1b.csv
scp azure-tpch-2:/mnt/data/index-prefetch-test-20260811/20260812-155735/results.csv  azure-2.csv
