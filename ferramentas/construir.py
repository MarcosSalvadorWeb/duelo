"""Monta `src/duelo/mod/duelo.pk3`: arte, armas, regras e sons.

Só precisa rodar quem mudar o jogo. É necessário o compilador `acc`
(https://github.com/ZDoom/acc): informe o caminho dele em ACC, e a pasta dos
arquivos .acs em ACC_INCLUDE.

    ACC=/caminho/acc ACC_INCLUDE=/caminho/acc-fontes python ferramentas/construir.py
"""

import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "src"), str(RAIZ / "ferramentas")]

import arte  # noqa: E402
from duelo import arsenal  # noqa: E402

MOD = RAIZ / "src/duelo/mod"
SPRITE = arte.ARMAS_VISTA
SOM = {"p9": "tirop9", "vespa": "tirovesp", "falcao": "tirofalc", "escorpiao": "tiroesco", "escopeta": "tirocano",
       "sertao": "tirosert", "mare": "tiromare", "coral": "tirocora"}


def classe(chave: str) -> str:
    return "Arma" + chave.capitalize()


def decorate_arma(a: arsenal.Arma) -> str:
    c, s = classe(a.chave), SPRITE[a.chave]
    slot = {"pistola": 2}.get(a.tipo, 3)
    chao = s[:3] + "X"
    tiro = "\n".join([
        f"    {s} B 2 Bright A_FireBullets({a.abertura}, {a.abertura * .7:.2f}, {a.balas if a.balas > 1 else -1}, {a.dano}, \"Faisca\", 1)",
        f"    {s} A 0 A_SetPitch(pitch - {a.coice})",
        f"    {s} A {max(1, a.intervalo - 2)}",
        f"    {s} A 0 A_ReFire" if a.automatica else f"    {s} A 1 A_WeaponReady(WRF_NOFIRE)",
    ])
    luneta = f"""
  AltFire:
    {s} A 0 A_JumpIfInventory("Luneta", 1, "Desfaz")
    {s} A 0 A_GiveInventory("Luneta", 1)
    {s} A 6 A_ZoomFactor(4.0)
    goto Ready
  Desfaz:
    {s} A 0 A_TakeInventory("Luneta", 1)
    {s} A 6 A_ZoomFactor(1.0)
    goto Ready""" if a.chave == "coral" else ""
    return f"""
actor Pente{c} : Ammo {{ Inventory.Amount 0 Inventory.MaxAmount {a.pente} Ammo.BackpackAmount 0 Ammo.BackpackMaxAmount {a.pente} }}
actor Reserva{c} : Ammo {{ Inventory.Amount 0 Inventory.MaxAmount {a.reserva} Ammo.BackpackAmount 0 Ammo.BackpackMaxAmount {a.reserva} }}
actor {c} : Weapon
{{
  Weapon.SlotNumber {slot}
  Weapon.SelectionOrder {900 - a.preco // 10}
  Weapon.AmmoType1 "Pente{c}"
  Weapon.AmmoType2 "Reserva{c}"
  Weapon.AmmoUse1 1
  Weapon.AmmoGive1 {a.pente}
  Weapon.AmmoGive2 {a.reserva}
  Weapon.Kickback 40
  Inventory.PickupSound "duelo/pegar"
  Inventory.PickupMessage ""
  AttackSound "duelo/{a.chave}"
  +WEAPON.NOAUTOFIRE +WEAPON.AMMO_OPTIONAL +WEAPON.NOALERT +WEAPON.NOAUTOAIM
  Scale 0.6
  States
  {{
  Spawn:
    {chao} A -1
    stop
  Ready:
    {s} A 1 A_WeaponReady(WRF_ALLOWRELOAD)
    loop
  Select:
    {s} A 0 A_ZoomFactor(1.0)
    {s} A 0 A_TakeInventory("Luneta", 1)
  Sobe:
    {s} A 1 A_Raise
    {s} A 0 A_Raise
    {s} A 0 A_Raise
    loop
  Deselect:
    {s} A 0 A_ZoomFactor(1.0)
  Desce:
    {s} A 1 A_Lower
    {s} A 0 A_Lower
    {s} A 0 A_Lower
    loop
  Fire:
    {s} A 0 A_JumpIfInventory("Pente{c}", 1, "Atira")
    {s} A 0 A_JumpIfInventory("Reserva{c}", 1, "Reload")
    {s} A 8 A_PlaySound("duelo/vazio", CHAN_WEAPON)
    goto Ready
  Atira:
    {s} A 0 A_AlertMonsters
    {s} A 0 ACS_ExecuteAlways(930, 0, {a.id})
{tiro}
    goto Ready
  Hold:
    {s} A 0 A_JumpIfInventory("Pente{c}", 1, "Atira")
    goto Ready
  Reload:
    {s} A 0 A_JumpIfInventory("Pente{c}", 0, "Ready")
    {s} A 0 A_JumpIfInventory("Reserva{c}", 1, 1)
    goto Ready
    {s} A 0 A_ZoomFactor(1.0)
    {s} A 0 A_TakeInventory("Luneta", 1)
    {s} C 6 A_PlaySound("duelo/recarga", CHAN_WEAPON)
    {s} D {a.recarga // 2}
    {s} C {a.recarga - a.recarga // 2 - 6}
  Enche:
    {s} C 0 A_JumpIfInventory("Pente{c}", 0, "Pronta")
    {s} C 0 A_JumpIfInventory("Reserva{c}", 1, 1)
    goto Pronta
    {s} C 0 A_TakeInventory("Reserva{c}", 1)
    {s} C 0 A_GiveInventory("Pente{c}", 1)
    loop
  Pronta:
    {s} A 4
    goto Ready{luneta}
  }}
}}
"""


def decorate_granada(n: int, chave: str, som_final: str) -> str:
    s, c = SPRITE[chave], "Granada" + chave.capitalize()
    return f"""
actor Muni{c} : Ammo {{ Inventory.Amount 1 Inventory.MaxAmount 1 }}
actor {c} : Weapon
{{
  Weapon.SlotNumber {n}
  Weapon.SelectionOrder {3000 + n}
  Weapon.AmmoType1 "Muni{c}"
  Weapon.AmmoUse1 1
  Weapon.AmmoGive1 1
  +WEAPON.NOAUTOFIRE +WEAPON.NOALERT
  States
  {{
  Ready:
    {s} A 1 A_WeaponReady
    loop
  Select:
    {s} A 1 A_Raise
    {s} A 0 A_Raise
    {s} A 0 A_Raise
    loop
  Deselect:
    {s} A 1 A_Lower
    {s} A 0 A_Lower
    {s} A 0 A_Lower
    loop
  Fire:
    {s} A 8 A_PlaySound("duelo/pino", CHAN_WEAPON)
    {s} B 4 A_FireCustomMissile("Lancada{c}", 0, 1, 0, 6)
    {s} B 0 ACS_ExecuteAlways(931, 0, {n})
    TNT1 A 10
    TNT1 A 0 A_TakeInventory("{c}", 1)
    goto Ready
  }}
}}
actor Lancada{c}
{{
  Radius 5 Height 6 Speed 22 Gravity 0.55 Damage 0 Scale 0.45
  PROJECTILE -NOGRAVITY
  BounceType "Doom" BounceFactor 0.45 WallBounceFactor 0.5 BounceCount 20
  States
  {{
  Spawn:
    {s[:3]}X A 45
    goto Death
  Death:
    TNT1 A 0 A_NoGravity
    {som_final}
    stop
  }}
}}
"""


def decorate() -> str:
    partes = ["""
actor Luneta : Inventory { Inventory.MaxAmount 1 }
actor Faisca : BulletPuff replaces BulletPuff { }

actor Jogador : DoomPlayer
{
  Player.DisplayName "Jogador"
  Player.StartItem "ArmaFaca"
  Player.ForwardMove 0.62, 0.62
  Player.SideMove 0.62, 0.6
  Player.JumpZ 8.6
  Player.MaxHealth 100
  Player.DamageScreenColor "90 10 00", 0.35
  Player.ViewHeight 46
  Player.AttackZOffset 12
  +NOBLOODDECALS
}

actor ArmaFaca : Weapon
{
  Weapon.SlotNumber 1
  Weapon.SelectionOrder 5000
  +WEAPON.MELEEWEAPON +WEAPON.NOAUTOFIRE +WEAPON.NOALERT
  States
  {
  Ready:
    FACA A 1 A_WeaponReady
    loop
  Select:
    FACA A 1 A_Raise
    FACA A 0 A_Raise
    FACA A 0 A_Raise
    loop
  Deselect:
    FACA A 1 A_Lower
    FACA A 0 A_Lower
    FACA A 0 A_Lower
    loop
  Fire:
    FACA A 3 A_PlaySound("duelo/faca", CHAN_WEAPON)
    FACA B 6 A_CustomPunch(50, 1, 0, "Faisca", 74)
    FACA A 9
    goto Ready
  }
}
"""]
    partes += [decorate_arma(a) for a in arsenal.ARMAS]
    explode = """EXPL A 0 A_PlaySound("duelo/explosao", CHAN_BODY, 1.0, 0, 0.3)
    EXPL A 3 Bright A_Explode(105, 190, 1)
    EXPL BC 4 Bright
    EXPL D 6"""
    fumaca = """TNT1 A 0 A_PlaySound("duelo/fumaca", CHAN_BODY, 1.0)
    TNT1 A 0 A_SpawnItemEx("Fumaceira")"""
    clarao = """EXPL A 0 A_PlaySound("duelo/clarao", CHAN_BODY, 1.0, 0, 0.3)
    EXPL A 0 ACS_ExecuteAlways(932, 0)
    EXPL A 4 Bright"""
    for (_, chave, *_), n, fim in zip(arsenal.BOMBAS, (4, 5, 6), (explode, fumaca, clarao)):
        partes.append(decorate_granada(n, chave, fim))
    partes.append("""
actor Fumaceira
{
  Radius 4 Height 4
  +NOINTERACTION +NOBLOCKMAP
  States
  {
  Spawn:
    TNT1 A 0 NoDelay Thing_ChangeTID(0, 700)
    TNT1 AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA 12 A_SpawnItemEx("Nuvem", random(-70,70), random(-70,70), random(0,70), 0, 0, 0.12, 0, 128)
    stop
  }
}
actor Nuvem
{
  Radius 2 Height 2 Scale 1.5
  +NOINTERACTION +NOBLOCKMAP +CLIENTSIDEONLY
  RenderStyle Translucent Alpha 0.92
  States
  {
  Spawn:
    NUVE A 0 NoDelay A_Jump(170, 1, 2)
    NUVE A 60
    NUVE B 40
    NUVE C 20 A_SetTranslucent(0.6)
    NUVE C 15 A_SetTranslucent(0.3)
    stop
  }
}
actor BombaPlantada
{
  Radius 10 Height 10 Scale 0.7
  +NOBLOCKMONST
  States
  {
  Spawn:
    BOMX A -1
    stop
  }
}
actor ExplosaoFinal
{
  Radius 4 Height 4 Scale 6.0
  +NOINTERACTION
  States
  {
  Spawn:
    EXPL A 0 NoDelay A_PlaySound("duelo/explosao", CHAN_BODY, 1.0, 0, 0)
    EXPL A 5 Bright
    EXPL B 7 Bright
    EXPL C 8 Bright
    EXPL D 14
    stop
  }
}
""")
    for nome, s in (("Moeda", "MOED"), ("Reliquia", "RELI")):
        partes.append(f"""
actor {nome} : CustomInventory
{{
  Inventory.PickupSound "duelo/moeda" Inventory.PickupMessage "" Scale 0.5
  +FLOATBOB
  States
  {{
  Spawn:
    {s} ABCD 5 Bright
    loop
  Pickup:
    TNT1 A 0 ACS_ExecuteAlways({933 if nome == 'Moeda' else 934}, 0)
    stop
  }}
}}""")
    partes.append("""
actor Kit : Health { Inventory.Amount 50 Inventory.MaxAmount 100 Inventory.PickupMessage "" Inventory.PickupSound "duelo/pegar" Scale 0.5
  States { Spawn:
    KITS A -1
    stop } }
actor Colete : BasicArmorPickup { Armor.SavePercent 50 Armor.SaveAmount 100 Inventory.PickupMessage "" Inventory.PickupSound "duelo/pegar" Scale 0.5
  States { Spawn:
    COLE A -1
    stop } }
""")
    for time, s in (("Atacante", "ATAC"), ("Defensor", "DEFE")):
        partes.append(f"""
actor Rival{time}
{{
  Health 100 Radius 16 Height 56 Mass 5000 Scale 0.5 MaxStepHeight 24
  +SOLID +SHOOTABLE +ISMONSTER -COUNTKILL +NOBLOODDECALS +FLOORCLIP +DONTTHRUST
  PainChance 0
  States
  {{
  Spawn:
    {s} A 5
    loop
  Andar:
    {s} ABCD 5
    loop
  Missile:
    {s} F 3 Bright
    {s} A 6
    goto Spawn
  Pain:
    {s} G 6
    goto Spawn
  Death:
    {s} H 4 A_PlaySound("duelo/dor", CHAN_VOICE)
    {s} I 4 A_NoBlocking
    {s} J 4
    {s} K -1
    stop
  }}
}}""")
    return "\n".join(partes)


def outros() -> dict[str, bytes]:
    mapas = "\n".join(f"""
map MAP{i:02d} "{nome}"
{{
  sky1 = "{ceu}"
  gravity = 800
  aircontrol = 0.05
  noinfighting
  nocheckswitchrange
}}""" for i, (nome, ceu) in enumerate((("Duna", "CEUDIA"), ("Porto", "CEUTARDE"), ("Telhados", "CEUNOITE")), 1))
    sons = "\n".join(f'duelo/{k} {v}\n{v} {v}' for k, v in {
        **SOM, **{n: n for n in ("faca", "recarga", "vazio", "pino", "passo", "explosao", "fumaca", "clarao", "bip", "plantou",
                                 "desarmou", "moeda", "pegar", "compra", "nega", "vitoria", "derrota", "dor")}}.items())
    linhas = {}
    for l in sons.splitlines():
        linhas.setdefault(l.split()[0], l)
    return {
        "MAPINFO": f"""gameinfo {{ playerclasses = "Jogador" }}
clearskills
skill normal {{ AmmoFactor = 1 DamageFactor = 1 SpawnFilter = Normal }}
{mapas}
""".encode(),
        "SNDINFO": "\n".join(l for k, l in linhas.items() if k.startswith("duelo/")).encode(),
        "FONTDEFS": b"FMEDIA { TEMPLATE FMD%03d BASE 33 FIRST 33 COUNT 223 SPACEWIDTH 7 }\nFGRANDE { TEMPLATE FGR%03d BASE 33 FIRST 33 COUNT 223 SPACEWIDTH 11 }\n",
        "loadacs.txt": b"duelo",
        "MENUDEF": """ListMenu "MainMenu"
{
  StaticPatch 30, 10, "M_DOOM"
  Position 97, 90
  Font "BigFont", "Untranslated"
  Linespacing 20
  TextItem "Opções", "o", "OptionsMenu"
  TextItem "Sair da partida", "s", "QuitMenu"
}
""".encode("latin-1"),
    }


def paleta_original() -> bytes:
    import struct

    import vizdoom

    wad = (Path(vizdoom.__file__).parent / "freedoom2.wad").read_bytes()
    _, n, onde = struct.unpack("<4sii", wad[:12])
    for i in range(n):
        inicio, tamanho, nome = struct.unpack("<ii8s", wad[onde + 16 * i:onde + 16 * i + 16])
        if nome.rstrip(b"\0") == b"PLAYPAL":
            return wad[inicio:inicio + tamanho]
    raise SystemExit("Não achei a paleta original.")


def main() -> None:
    acc, inclui = os.environ.get("ACC", "acc"), os.environ.get("ACC_INCLUDE", ".")
    with tempfile.TemporaryDirectory() as pasta:
        # O jogo lê os textos em Latin-1.
        fonte = Path(pasta) / "duelo.acs"
        tabela = ", ".join
        numeros = "\n".join(
            f"int {nome}[9] = {{ 0, {tabela(str(int(f(a))) for a in arsenal.ARMAS)} }};" for nome, f in {
                "A_DANO": lambda a: a.dano * a.balas * (.6 if a.balas > 1 else 1), "A_INTERVALO": lambda a: a.intervalo + (0 if a.automatica else 4),
                "A_PENTE": lambda a: a.pente, "A_RECARGA": lambda a: a.recarga, "A_ABERTURA": lambda a: a.abertura * 100, "A_PRECO": lambda a: a.preco}.items())
        numeros += "\n" + "\n".join(
            f"str {nome}[9] = {{ \"\", {tabela(f(a) for a in arsenal.ARMAS)} }};" for nome, f in {
                "A_CLASSE": lambda a: f'"{classe(a.chave)}"', "A_PENTES": lambda a: f'"Pente{classe(a.chave)}"',
                "A_RESERVAS": lambda a: f'"Reserva{classe(a.chave)}"', "A_NOME": lambda a: f'"{a.nome}"', "A_SOM": lambda a: f'"duelo/{a.chave}"'}.items())
        numeros += f"\n#define D_INICIAL {arsenal.DINHEIRO_INICIAL}\n#define D_MAXIMO {arsenal.DINHEIRO_MAXIMO}\n#define P_VITORIA {arsenal.PREMIO_VITORIA}\n#define P_DERROTA {arsenal.PREMIO_DERROTA}\n#define P_ABATE {arsenal.PREMIO_ABATE}\n#define P_BOMBA {arsenal.PREMIO_BOMBA}\n#define PRECO_COLETE {arsenal.COLETE}\n"
        texto = (MOD / "duelo.acs").read_text(encoding="utf-8").replace("//@ARSENAL", numeros)
        fonte.write_bytes(texto.encode("latin-1"))
        saida = Path(pasta) / "duelo.o"
        r = subprocess.run([acc, "-i", inclui, str(fonte), str(saida)], capture_output=True, text=True)
        if not saida.exists():
            sys.exit(r.stdout + r.stderr)
        arquivos = arte.gerar(arsenal.itens_da_loja()) | outros()
        arquivos |= arte.paleta(arquivos, paleta_original())
        arquivos |= {"DECORATE": decorate().encode("latin-1"), "acs/duelo.o": saida.read_bytes()}
    # A central usa as mesmas figuras do jogo.
    site = RAIZ / "src/duelo/web/static/arte"
    site.mkdir(parents=True, exist_ok=True)
    (site / "ceu.png").write_bytes(arquivos["textures/CEUDIA.png"])
    (site / "rival.png").write_bytes(arquivos["sprites/ATACA2.png"])
    (site / "icone.png").write_bytes(arquivos["sprites/BOMXA0.png"])
    with zipfile.ZipFile(MOD / "duelo.pk3", "w", zipfile.ZIP_DEFLATED) as z:
        for nome, dados in sorted(arquivos.items()):
            info = zipfile.ZipInfo(nome, (2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, dados)
    print(f"{MOD / 'duelo.pk3'}: {len(arquivos)} arquivos, {(MOD / 'duelo.pk3').stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
