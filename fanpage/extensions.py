"""Shared Flask extension instances (initialised in the app factory)."""

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
