"""Local web app entrypoint. Run: python app.py [--help]"""
from openfont.web import create_app, main

__all__ = ["create_app", "main"]

if __name__ == "__main__":
    main()
