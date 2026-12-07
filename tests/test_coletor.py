import os
import time

import coletor_odoo


def test_limpar_screenshots_antigos(tmp_path):
    velho = tmp_path / "20261001_080000_erro.png"
    novo = tmp_path / "20261201_080000_erro.png"
    outro = tmp_path / "anotacao.txt"
    for arquivo in (velho, novo, outro):
        arquivo.write_bytes(b"x")
    quarenta_dias = time.time() - 40 * 86400
    os.utime(velho, (quarenta_dias, quarenta_dias))
    os.utime(outro, (quarenta_dias, quarenta_dias))

    assert coletor_odoo.limpar_screenshots_antigos(str(tmp_path), dias=30) == 1
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted([outro.name, novo.name])


def test_limpar_screenshots_sem_pasta(tmp_path):
    assert coletor_odoo.limpar_screenshots_antigos(str(tmp_path / "nao_existe")) == 0
