
from linkarchivetools import Backup, parse_backup_commandline

def main():
    parser, args = parse_backup_commandline()

    if not args.backup and not args.restore and not args.analyze and not args.vacuum and not args.reindex and not args.sequence_update:
        parser.print_help()

    else:
        b = Backup(args)
        b.process()


if __name__ == "__main__":
    main()
