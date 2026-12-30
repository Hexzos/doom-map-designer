from pathlib import Path
from zipfile import ZIP_DEFLATED,ZIP_STORED,ZipFile

import pytest

from dmd.materials import MaterialRegistry,TextureResolver
from dmd.vfs import DirectoryArchive,Pk4Archive,VfsError,VirtualFileSystem,build_game_vfs,normalize_virtual_path

PNG=b"\x89PNG\r\n\x1a\nsynthetic-dmd-owned"

def pk4(path,files,compression=ZIP_DEFLATED):
    with ZipFile(path,"w",compression=compression) as archive:
        for name,data in files.items():archive.writestr(name,data)
    return path

def test_pk4_indexes_and_opens_text_binary_on_demand_without_extraction(tmp_path):
    path=pk4(tmp_path/"test.pk4",{"materials/test.mtr":"textures/test/wall { diffusemap textures/test/wall }","textures/test/wall.tga":PNG})
    source=Pk4Archive(path);vfs=VirtualFileSystem();vfs.mount(source)
    assert vfs.iter_files("materials/",extension=".mtr")==("materials/test.mtr",)
    assert vfs.open_text("materials\\test.mtr").startswith("textures/test/wall") and vfs.open_binary("textures/test/wall.tga")==PNG
    assert list(tmp_path.iterdir())==[path]

def test_directory_and_pk4_share_api_and_mod_loose_override_is_deterministic(tmp_path):
    root=tmp_path/"doom";base=root/"base";mod=root/"mymod";base.mkdir(parents=True);mod.mkdir()
    pk4(base/"pak001.pk4",{"textures/test/foo.tga":b"one","materials/a.mtr":"textures/test/a { }"})
    pk4(base/"pak002.pk4",{"textures/test/foo.tga":b"two"})
    (mod/"textures/test").mkdir(parents=True);(mod/"textures/test/foo.tga").write_bytes(b"loose")
    vfs=build_game_vfs(root,mod="mymod");resolved=vfs.resolve("textures/test/foo.tga")
    assert vfs.open_binary(resolved.virtual_path)==b"loose" and resolved.winning_source=="MOD:Loose Files"
    assert "BASE:pak002.pk4" in resolved.shadowed_sources and vfs.stats()["override_count"]==2

@pytest.mark.parametrize("compression",(ZIP_STORED,ZIP_DEFLATED))
def test_pk4_stored_and_deflated(compression,tmp_path):
    path=pk4(tmp_path/f"{compression}.pk4",{"materials/a.mtr":"textures/a { }"},compression);assert Pk4Archive(path).open_text("materials/a.mtr")=="textures/a { }"

def test_corrupt_pk4_and_traversal_are_local_diagnostics(tmp_path):
    root=tmp_path/"doom";base=root/"base";base.mkdir(parents=True);(base/"broken.pk4").write_bytes(b"not zip");pk4(base/"valid.pk4",{"../evil.txt":"bad","materials/good.mtr":"textures/good { }"})
    vfs=build_game_vfs(root);codes={item.code for item in vfs.diagnostics()}
    assert vfs.contains("materials/good.mtr") and not vfs.contains("evil.txt") and {"ARCHIVE_INVALID_ZIP","VFS_PATH_INVALID"}<=codes
    assert not (tmp_path/"evil.txt").exists()

def test_invalid_virtual_paths_rejected():
    for value in ("../evil","/absolute","C:\\evil","a/../b"):
        with pytest.raises(VfsError,match="VFS_PATH_INVALID"):normalize_virtual_path(value)

def test_material_registry_discovers_pk4_provenance_preview_and_reload(tmp_path):
    root=tmp_path/"doom";base=root/"base";base.mkdir(parents=True);archive=base/"pak001.pk4"
    pk4(archive,{"materials/test.mtr":"textures/test/wall { qer_editorimage textures/test/wall }","textures/test/wall.tga":PNG})
    registry=MaterialRegistry.from_profile({"name":"doom3_default"},root);report=registry.discover();entry=registry.resolve("textures/test/wall")
    assert report.materials_indexed==1 and entry.vfs_source=="BASE:pak001.pk4" and entry.preview_state=="PREVIEW_READY" and registry.preview_bytes(entry.name)==PNG
    pk4(archive,{"materials/test.mtr":"textures/test/changed { diffusemap textures/test/wall.tga }","textures/test/wall.tga":b"changed"});registry.reload()
    assert registry.resolve("textures/test/changed") and registry.preview_bytes("textures/test/changed")==b"changed"

def test_material_preview_uses_first_resolvable_representative_stage(tmp_path):
    root=tmp_path/"doom";base=root/"base";base.mkdir(parents=True);pk4(base/"pak001.pk4",{"materials/test.mtr":"textures/test/multi { qer_editorimage textures/missing/editor diffusemap textures/test/real { map $lightmap } }","textures/test/real.tga":PNG})
    registry=MaterialRegistry.from_profile({},root);registry.discover();entry=registry.resolve("textures/test/multi");assert entry.preview_state=="PREVIEW_READY" and entry.preview_image=="textures/test/real.tga" and registry.preview_bytes(entry.name)==PNG

def test_missing_root_is_nonfatal_and_unknown_assets_remain_unresolved():
    registry=MaterialRegistry.from_profile({},Path("definitely/not/a/game/root"));report=registry.discover()
    assert report.materials_indexed==0 and any(item.code=="GAME_ROOT_NOT_FOUND" for item in report.diagnostics) and registry.resolve("textures/custom/missing") is None
