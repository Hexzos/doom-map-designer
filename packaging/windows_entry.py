"""Canonical frozen Windows GUI entry point."""

if __name__ == "__main__":
    from multiprocessing import freeze_support
    freeze_support()
    from dmd.gui.application import main
    raise SystemExit(main())
