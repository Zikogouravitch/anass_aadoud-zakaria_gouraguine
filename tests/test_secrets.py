"""Tests de T22 : configuration contrôlée, secrets Docker, gestion des secrets."""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest
from pydantic import ValidationError

from support_agent import config, gestion_secrets, securite

SECRET = "s" * 48


@pytest.fixture
def propre(monkeypatch: pytest.MonkeyPatch) -> None:
    for nom in ("JWT_SECRET", "JWT_DUREE_MINUTES", "SEUIL_ABSTENTION", "API_URL", "OLLAMA_URL"):
        monkeypatch.delenv(nom, raising=False)


def _reglages(**kw: object) -> config.Settings:
    return config.Settings(_env_file=None, **kw)  # type: ignore[call-arg, arg-type]


# --- configuration contrôlée ------------------------------------------------------------


@pytest.mark.usefixtures("propre")
@pytest.mark.parametrize(("variable", "valeur"), [
    ("JWT_DUREE_MINUTES", "0"), ("JWT_DUREE_MINUTES", "2000"), ("JWT_DUREE_MINUTES", "abc"),
    ("SEUIL_ABSTENTION", "1.5"), ("SEUIL_ABSTENTION", "-0.1"),
    ("API_URL", "api:8000"), ("OLLAMA_URL", "ftp://x"),
])
def test_configuration_invalide_refusee(monkeypatch: pytest.MonkeyPatch, variable: str,
                                        valeur: str) -> None:
    monkeypatch.setenv(variable, valeur)
    with pytest.raises(ValidationError):
        _reglages()


@pytest.mark.usefixtures("propre")
def test_adresses_normalisees(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_URL", "https://api.exemple/")
    assert _reglages().api_url == "https://api.exemple"


@pytest.mark.usefixtures("propre")
def test_secret_jamais_affiche(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JWT_SECRET", SECRET)
    r = _reglages()
    assert SECRET not in repr(r) and SECRET not in str(r.model_dump())
    assert r.jwt_secret.get_secret_value() == SECRET


# --- secrets Docker : fichier dans /run/secrets ------------------------------------------


@pytest.mark.usefixtures("propre")
def test_fichier_secret_passe_avant_l_environnement(monkeypatch: pytest.MonkeyPatch,
                                                    tmp_path: Path) -> None:
    (tmp_path / "jwt_secret").write_text("f" * 40 + "\n", encoding="utf-8")
    monkeypatch.setenv("JWT_SECRET", "e" * 40)  # un vieux JWT_SECRET de .env ou du système
    r = _reglages(_secrets_dir=tmp_path)
    assert r.jwt_secret.get_secret_value() == "f" * 40  # fin de ligne retirée


@pytest.mark.usefixtures("propre")
def test_get_settings_lit_le_dossier_des_secrets(monkeypatch: pytest.MonkeyPatch,
                                                 tmp_path: Path) -> None:
    monkeypatch.setattr(config, "SECRETS", tmp_path)
    (tmp_path / "jwt_secret").write_text("g" * 40, encoding="utf-8")
    assert config.get_settings().jwt_secret.get_secret_value() == "g" * 40
    monkeypatch.setattr(config, "SECRETS", tmp_path / "absent")  # hors Docker : ignoré
    monkeypatch.setenv("JWT_SECRET", "h" * 40)
    assert config.get_settings().jwt_secret.get_secret_value() == "h" * 40


def test_securite_utilise_le_secret_du_fichier(monkeypatch: pytest.MonkeyPatch,
                                               tmp_path: Path) -> None:
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.setattr(config, "SECRETS", tmp_path)
    (tmp_path / "jwt_secret").write_text(SECRET, encoding="utf-8")
    assert securite.secret() == SECRET
    jeton, _ = securite.creer_jeton("alice", securite.Role.EMPLOYE)
    assert securite.lire_jeton(jeton).nom == "alice"
    (tmp_path / "jwt_secret").write_text("r" * 48, encoding="utf-8")  # rotation
    with pytest.raises(Exception) as e:
        securite.lire_jeton(jeton)
    assert getattr(e.value, "status_code", None) == 401


# --- gestion_secrets : création, rotation, contrôle -----------------------------------


def test_creer_puis_refuser_d_ecraser(tmp_path: Path) -> None:
    fichier = gestion_secrets.creer(tmp_path / "secrets")
    premier = fichier.read_text(encoding="utf-8")
    assert len(premier.strip()) >= 64 and premier.endswith("\n")
    with pytest.raises(FileExistsError):
        gestion_secrets.creer(tmp_path / "secrets")
    gestion_secrets.creer(tmp_path / "secrets", force=True)  # rotation
    assert fichier.read_text(encoding="utf-8") != premier
    if os.name == "posix":  # pragma: no cover - droits POSIX seulement
        assert stat.S_IMODE(fichier.stat().st_mode) == 0o600


def _projet(racine: Path, secret: str | None = SECRET, env: str = "") -> Path:
    (racine / ".gitignore").write_text(".env\nsecrets/\n", encoding="utf-8")
    (racine / ".dockerignore").write_text(".env\nsecrets\n", encoding="utf-8")
    (racine / ".env.example").write_text("JWT_SECRET=\n# commentaire\nAUTRE=1\n",
                                         encoding="utf-8")
    if env:
        (racine / ".env").write_text(env, encoding="utf-8")
    if secret is not None:
        (racine / "secrets").mkdir()
        (racine / "secrets" / "jwt_secret.txt").write_text(secret, encoding="utf-8")
    return racine


def test_verifier_configuration_correcte(tmp_path: Path) -> None:
    assert gestion_secrets.verifier(_projet(tmp_path)) == ([], [])


def test_verifier_avertit_si_jwt_dans_env(tmp_path: Path) -> None:
    problemes, avertissements = gestion_secrets.verifier(
        _projet(tmp_path, env="JWT_SECRET='abc'\n"))
    assert problemes == [] and "JWT_SECRET est aussi dans .env" in avertissements[0]


@pytest.mark.parametrize(("casse", "attendu"), [
    ("absent", "secret absent"),
    ("court", "trop court"),
    ("gitignore", "« secrets/ »"),
    ("dockerignore", "dans l'image"),
    ("env_git", "« .env »"),
    ("exemple", ".env.example contient"),
])
def test_verifier_problemes(tmp_path: Path, casse: str, attendu: str) -> None:
    racine = _projet(tmp_path, secret=None if casse == "absent" else
                     ("x" * 10 if casse == "court" else SECRET))
    if casse == "gitignore":
        (racine / ".gitignore").write_text(".env\n", encoding="utf-8")
    if casse == "env_git":
        (racine / ".gitignore").write_text("secrets/\n", encoding="utf-8")
    if casse == "dockerignore":
        (racine / ".dockerignore").write_text(".env\n", encoding="utf-8")
    if casse == "exemple":
        (racine / ".env.example").write_text("JWT_SECRET=valeur-poussee\n", encoding="utf-8")
    problemes, _ = gestion_secrets.verifier(racine)
    assert any(attendu in p for p in problemes), problemes


def test_le_vrai_projet_est_conforme_sauf_le_secret() -> None:
    """Dans le dépôt : ignores et .env.example corrects ; le secret n'existe qu'en local."""
    problemes, _ = gestion_secrets.verifier()
    assert all(p.startswith("secret absent") for p in problemes), problemes


def test_cli(monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
             capsys: pytest.CaptureFixture[str]) -> None:
    racine = _projet(tmp_path, secret=None)
    monkeypatch.setattr(gestion_secrets, "RACINE", racine)
    monkeypatch.setattr(gestion_secrets, "DOSSIER", racine / "secrets")
    assert gestion_secrets.main(["verifier"]) == 1
    assert "secret absent" in capsys.readouterr().err
    assert gestion_secrets.main(["creer"]) == 0
    sortie = capsys.readouterr().out
    assert "contenu non affiché" in sortie
    secret = (racine / "secrets" / "jwt_secret.txt").read_text(encoding="utf-8").strip()
    assert secret not in sortie  # jamais affiché
    assert gestion_secrets.main(["creer"]) == 1  # existe déjà
    assert gestion_secrets.main(["creer", "--force"]) == 0
    assert "Rotation" in capsys.readouterr().out
    (racine / ".env").write_text("JWT_SECRET=abc\n", encoding="utf-8")
    assert gestion_secrets.main(["verifier"]) == 0
    sortie = capsys.readouterr().out
    assert "Avertissement" in sortie and "OK" in sortie
