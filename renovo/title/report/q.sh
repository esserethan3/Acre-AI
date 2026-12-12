#!/bin/bash
cd ~/mnt/"Texas GLO Project"/db/_q
n=$1; rm -f $n.sql.out $n.sql.done; cat > $n.sql
for i in $(seq 1 90); do [ -f $n.sql.done ] && break; sleep 2; done; cat $n.sql.out
