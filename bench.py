from sys import argv
from tool import cli

if __name__ == '__main__':
    cli(['study', *argv[1:]])
