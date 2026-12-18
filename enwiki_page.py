import gzip


D = "/home/dinhhuy2010/trees/enwiki/enwiki-20261201-page.sql.gz"

# da = mwsql.Dump.from_file(D)
with gzip.open(D, "rt") as f:
    for line in f:
        print(line)
