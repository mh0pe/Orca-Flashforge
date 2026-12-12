#!/usr/bin/env python3
"""Preserve every frozen source obligation and select explicit stable destinations.

This destination/qualification ledger is not an execution-coverage assessor.
Selecting a destination never discharges the immutable original-source gate.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
UPSTREAM = "40c05129f566f3aef354ef4f9a6b3761fc678365"
ORIGINAL = "c45cc8216c184574c36873314ae7caea67c7a1ad"
OLD_TARGET = "cb660ecfa5cd3913dcda7a73f892801bf3359d31"
SDK = "sdk/flashforge-sdk"
EXTENSION = SDK + "/extensions/orca"
INPUT_HASHES = {
    "original-baseline.json": "c77b4f21fc216193536a98f1df1f5c437d7b2ca4a7fd34147e4f22722a6592c0",
    "original-scope.json.gz": "16d2b47185a5b0b1c8dc2a2a19e91945060693219d5fe0915b5ebe0d87170734",
    "original-coverage-assessment.json.gz": "933ef160aab7e089506ade8b9a1bb03d9ee844697fa8e75a7cffcec7458976a8",
    "original-tree-map.json.gz": "c05ae7a924fbd5b2157cd2bd2903a4aec6e0ac7305ed1f6d4f95a9ec4d2226d5",
}


class LedgerError(ValueError):
    pass


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_input(name: str) -> dict:
    data = (HERE / "inputs" / name).read_bytes()
    if name.endswith(".gz"):
        data = gzip.decompress(data)
    if digest(data) != INPUT_HASHES[name]:
        raise LedgerError(f"frozen input changed: {name}")
    return json.loads(data)


def json_bytes(value: object) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def compressed(value: object) -> bytes:
    output = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=output, mtime=0) as handle:
        handle.write(json_bytes(value))
    return output.getvalue()


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=ROOT)


def tree_entries(commit: str) -> tuple[dict[str, dict], dict]:
    listing = git("ls-tree", "-r", "-z", commit)
    result = {}
    for record in listing.split(b"\0"):
        if not record:
            continue
        metadata, raw_path = record.split(b"\t", 1)
        mode, kind, blob = metadata.decode("ascii").split(" ")
        path = raw_path.decode("utf-8")
        if path in result:
            raise LedgerError(f"duplicate tree entry: {path}")
        result[path] = {"mode": mode, "kind": kind, "blob": blob}
    return result, {
        "commit": commit,
        "tree": git("rev-parse", commit + "^{tree}").decode().strip(),
        "leaf_entries": len(result),
        "nul_listing_sha256": digest(listing),
    }


def relationship(base: dict | None, fork: dict | None, target: dict | None) -> str:
    # All three identity fields matter. A mode change is not identity equality.
    if fork is None and target is None:
        return "both_absent"
    if fork is not None and fork == target:
        return "already_identical_to_fork"
    if target == base:
        return "target_unchanged_from_base"
    if base is None:
        return "new_path_collision"
    if fork is None:
        return "fork_deleted_target_modified"
    if target is None:
        return "fork_modified_target_deleted"
    return "divergent_modification"


def feature(title, destination, state, decision, remaining, evidence=()):
    return {
        "title": title, "destination": destination,
        "implementation_state": state, "decision": decision,
        "remaining_qualification": remaining,
        "upstream_evidence_paths": list(evidence),
        "original_execution_credit": False, "full_feature_parity_claimed": False,
    }


def feature_contracts() -> dict[str, dict]:
    native = ["Release build and native tests on Linux, macOS and Windows"]
    host = ["Exercise the installed stable-host capability with recorded fixture results"]
    return {
        "host_identity": feature("Application identity, icons and OS registration", "upstream OrcaSlicer host", "policy_selected",
            "Keep upstream application identity and package registrations. Identify Flashforge support through the extension manifest; do not replay fork renames or upstream entry-point deletions.",
            ["Packaged host launch and extension discovery on all desktop platforms"], ["src/OrcaSlicer.cpp", "src/OrcaSlicer.hpp"]),
        "host_shell": feature("Desktop tabs, menus and branded controls", "upstream GUI plus extension Pages", "partial",
            "Keep the stable host shell. Move custom device workflows to named extension capabilities instead of replacing MainFrame or core tabs.",
            ["Implement and qualify remaining custom Pages, menus and navigation"], ["src/slic3r/GUI/MainFrame.cpp"]),
        "provider_dispatch": feature("Printer-agent and preset dispatch", EXTENSION, "partial",
            "Use the stable printer-agent host contract for connect, telemetry and jobs. Do not emulate a Flashforge device by setting the Bambu printer flag.",
            host + ["Complete generic provider and preset binding, including real UI selection"], ["src/slic3r/Utils/NetworkAgent.hpp", "src/libslic3r/PresetBundle.cpp"]),
        "saved_devices": feature("Saved device name, location, model and selection", EXTENSION + "/flashforge_orca/config.py", "partial",
            "Use host-owned extension configuration. Retain an explicit import obligation for historical AppConfig local_machines data.",
            ["Implement opt-in, idempotent import of old device metadata without copying session credentials"]),
        "lan_transport": feature("LAN transport, discovery and cancellation", SDK + "/src and " + EXTENSION, "partial",
            "Use Rust bounded HTTP/UDP transports, correlated lifecycle and the installed printer agent. Transport admission is not execution proof.",
            host + ["Model and firmware qualification with authorized devices"]),
        "cloud_transport": feature("WAN connections and cloud device sessions", SDK + "/src", "partial",
            "Use injected endpoints and credentials in Rust services; host account/device views are a separate capability.",
            ["Complete account, device-session and event integration across desktop and mobile hosts"]),
        "device_telemetry": feature("Device identity, optional telemetry and status", SDK + "/src/models.rs and " + EXTENSION + "/flashforge_orca/mapping.py", "partial",
            "Preserve unknown and absent values, exact units and selected-device correlation. Map only qualified fields to the inherited host schema.",
            host + ["Remaining error, capabilities and multi-nozzle field mappings"]),
        "device_selection": feature("Device list, filter, setup and error presentation", EXTENSION + " Pages and printer-agent discovery", "partial",
            "Configured LAN selection and discovery are implemented. Rich fleet filtering, model picker and device error dialogs remain explicit UI work.",
            ["Fleet filtering, model presentation and error UI contracts"]),
        "print_transfer": feature("Single-device upload and print admission", EXTENSION + "/flashforge_orca/agent.py", "partial",
            "Use selected-plate G-code preparation, bounded upload, explicit start and cancellation outcomes through Rust. Acknowledgement stays distinct from observed execution.",
            host + ["Actual host verification, send-dialog and remote-file workflows"]),
        "fleet_jobs": feature("Multi-device and multi-plate job fanout", EXTENSION + " Pages and shared SDK job orchestration", "open",
            "Single-device support does not discharge fleet scheduling, partial failure, per-device progress or independent cancellation.",
            ["Implement bounded fleet admission and per-device outcomes", "Qualify partial failure and cancellation without automatic job replay"]),
        "material_station": feature("Material station, slots and tool mapping", EXTENSION + " Pages and SDK material commands", "partial",
            "Pages implements reported-slot and independent-material editors, configure/load/unload and exact reported file-tool-to-slot mapping through typed Rust commands. Model-qualified nozzle indexing and live synchronization remain separate obligations.",
            ["Actual embedded-page and physical station transitions, live synchronization and model-qualified multi-nozzle mapping"]),
        "heater_controls": feature("Temperature, axis and extended device controls", EXTENSION + "/flashforge_orca/mapping.py and Pages", "partial",
            "Use axis/home commands and complete heater-target snapshots. Pages adds enabled lights/filters, reported clear fan and complete print adjustments; a lost acknowledgement retains its pending target to prevent stale cross-field restoration.",
            ["Actual-host and physical fresh-target sequencing", "Standalone extrusion/calibration and model-specific capability qualification"]),
        "camera": feature("Camera stream reporting and playback", EXTENSION + " printer-agent camera capability and Pages", "partial",
            "Camera URL reporting is distinct from playback, start/stop and fullscreen behavior.",
            ["Qualify supported stream playback and camera lifecycle in the actual host"]),
        "timelapse": feature("Timelapse library, download and deletion", EXTENSION + " Pages and SDK media service", "partial",
            "Pages implements bounded list, selected-video download and deletion with typed Rust service plans. Downloads preserve signed queries on a separate credential-free origin context, audit the destination and retain atomic cleanup/no-overwrite semantics.",
            ["Actual embedded-page and storage-service qualification; playback and retention UI remain open"]),
        "remote_files": feature("Printer-local file browsing and printing", EXTENSION + " Pages and SDK file service", "partial",
            "Pages implements typed file listing, thumbnail selection, metadata and existing-file printing with fresh ready state and exact tool/slot mappings. No LAN deletion route is established or exposed.",
            ["Execute the file browser in the actual embedded host and qualify physical printing; independently recover any LAN deletion contract"]),
        "cloud_account": feature("Account login, refresh, binding and history", EXTENSION + " Pages and shared SDK account service", "partial",
            "Pages provides configured-provider password login/manual refresh, profile, account relationship and explicit binding/unbinding through Rust. Secrets stay in session memory; local sign-out does not claim remote token revocation.",
            ["Actual embedded account UI and persistent credential-store integration", "Vendor binding/session, remote sign-out, SMS and history qualification"]),
        "model_services": feature("Model generation, sharing and recommendation", EXTENSION + " optional Pages provider", "open",
            "These vendor workflows are independent of slicing and device transport. No guessed endpoint or inherited vendor credential is installed.",
            ["Recover and implement explicit provider contracts", "Qualify generation, download, share and recommendation UI"]),
        "diagnostics": feature("Log export and native crash reporting", "upstream diagnostics plus " + EXTENSION + " diagnostics", "partial",
            "Keep redacted SDK diagnostics and upstream logging. Fork Windows minidump production is a native host obligation, not a Python Pages feature.",
            ["Diagnostic bundle contract and Windows crash-reporting comparison"], ["src/dev-utils/BaseException.cpp"]),
        "downloads": feature("Model and support-file downloads", EXTENSION + " Pages and SDK download service", "partial",
            "Use bounded downloads with cancellation and temporary-file cleanup. Legacy downloader UI and model handoff need separate qualification.",
            ["Model import handoff, completed-file naming and cancellation UI"]),
        "web_bridge": feature("Embedded web messages and guide pages", EXTENSION + " Pages capability", "partial",
            "Registered Flashforge Devices Pages implements allowlisted typed messages, a bounded queue/worker, increasing request IDs, cancellation epochs, joined shutdown and explicit origin/file audits. Remote strings are text nodes and signed URLs are withheld from public results.",
            ["Execute the actual embedded web view and permission UI on supported host platforms; remaining vendor screens retain separate contracts"]),
        "model_import": feature("Textured OBJ, GLB and color-to-filament import", "upstream AssimpImport, TexturePainting and TextureToColor", "upstream_present",
            "Select the maintained upstream textured importer. Feature presence and five upstream regression cases do not establish parity with the repaired converter corpus.",
            native + ["Replay applicable repaired GLB/OBJ and color-clustering fixtures through the new importer"],
            ["src/libslic3r/Format/AssimpImport.cpp", "src/libslic3r/TexturePainting.cpp", "tests/libslic3r/test_texture_import.cpp", "tests/libslic3r/test_obj.cpp"]),
        "import_dependencies": feature("Vendored TinyGLTF payloads", "upstream Assimp and image dependencies", "policy_selected",
            "Do not copy the five exact third-party payloads into the extension. Preserve their original provenance exclusion and separately qualify the replacement importer.",
            ["Importer and packaging qualification"], ["src/libslic3r/Format/AssimpImport.cpp"]),
        "legacy_gcode": feature("Historical Orca-Flashforge and Flash Studio G-code", "src/libslic3r/Config.cpp and GCode/GCodeProcessor.cpp", "implemented",
            "Recognize both historical producer headers while retaining existing Orca and unrelated-producer behavior. Add configuration and preview regressions.",
            native, ["src/libslic3r/Config.cpp", "src/libslic3r/GCode/GCodeProcessor.cpp"]),
        "preview_volume": feature("Preview volume and filament flow", "upstream GCode writer and processor", "upstream_selected",
            "Derive preview volume from emitted E. The writer already applies filament_flow_ratio; replaying the fork multiplier would apply it twice. Add a physical-volume regression for three ratios.",
            native, ["src/libslic3r/GCode.cpp", "src/libslic3r/GCode/GCodeProcessor.cpp"]),
        "gcode_metadata": feature("Filament-statistics placement in exported G-code", EXTENSION + "/flashforge_orca/metadata.py and postprocess.py", "implemented",
            "The pinned original producer contract is implemented by a selected-agent stable slicing hook: relocate comment-only statistics/configuration to the header with bounded streaming, atomic replacement, idempotence and unchanged executable bytes. Eight focused file regressions establish the new implementation contract.",
            ["Execute the selected-agent slicing hook inside full stable Release hosts on Linux, macOS and Windows",
             "Qualify applicable firmware/header consumers against the emitted metadata; original execution coverage remains separate"]),
        "object_exclusion": feature("Klipper object exclusion", "upstream GCode object labels and Flashforge profiles", "upstream_present",
            "Use existing Klipper EXCLUDE_OBJECT_DEFINE/START/END behavior and profile flavor without a Flashforge-is-Bambu workaround.",
            native + ["Profile-based object-exclusion output fixtures"], ["src/libslic3r/GCode.cpp"]),
        "cut_placeholders": feature("Retraction and cutting placeholders", "upstream GCode placeholder setup", "upstream_present",
            "The target supplies retraction_distance_when_cut and long_retraction_when_cut for supported extruder paths. Retain upstream handling.",
            native + ["Single- and multiple-extruder placeholder qualification"], ["src/libslic3r/GCode.cpp"]),
        "support_simplification": feature("Support extrusion simplification", "upstream PrintObject::simplify_extrusion_path", "upstream_present",
            "The stable target already invokes support-path simplification with cancellation. Replaying the old preprocessor toggle is unnecessary.",
            native, ["src/libslic3r/PrintObject.cpp", "tests/fff_print/test_support_material.cpp"]),
        "pressure_equalizer": feature("Pressure equalizer assertion behavior", "upstream GCode/PressureEqualizer.cpp", "open",
            "Do not remove the upstream debug invariant solely because the fork commented it out. Retain the original input/regression obligation.",
            ["Determine triggering valid input and qualify current behavior"], ["src/libslic3r/GCode/PressureEqualizer.cpp"]),
        "mesh_backend": feature("Mesh boolean compilation and geometry", "upstream libslic3r/MeshBoolean.cpp", "upstream_present",
            "Select the current geometry backend; preserve the original verified-reuse integration obligation and repaired compile-case evidence.",
            native, ["src/libslic3r/MeshBoolean.cpp"]),
        "mesh_selection": feature("Invalid mesh selection guard", "upstream GUI_ObjectList.cpp", "upstream_present",
            "The stable get_mesh_errors_info overload rejects a negative object index before accessing model objects. Retain that guard.",
            native + ["GUI selection regression qualification"], ["src/slic3r/GUI/GUI_ObjectList.cpp"]),
        "bitmap_lifetime": feature("Object-tree bitmap-cache lifetime", "upstream ObjectDataViewModel.cpp", "open",
            "The fork changed deletion to clear on a global cache. Keep target ownership pending a concrete lifetime regression instead of replaying a potential leak.",
            ["Qualify model construction/destruction and shared bitmap ownership"], ["src/slic3r/GUI/ObjectDataViewModel.cpp"]),
        "plate_render": feature("Plate grid and bed presentation", "upstream 3DBed and PartPlate", "upstream_selected",
            "Keep target bed rendering and track gridline/visual differences as presentation decisions rather than slicing changes.",
            ["Visual regression review of target bed presentation"], ["src/slic3r/GUI/3DBed.cpp", "src/slic3r/GUI/PartPlate.cpp"]),
        "svg_assets": feature("SVG style classes in extension artwork", "extension assets with explicit presentation attributes", "open",
            "The fork added a local style-class parser to NanoSVG. Qualify or normalize retained artwork through the existing parser instead of copying that ad-hoc implementation.",
            ["Inventory retained artwork and qualify equivalent rendered colors"], ["deps_src/nanosvg/nanosvg.h"]),
        "flashforge_profiles": feature("Flashforge preset identities, tuning and compatibility", "resources/profiles/Flashforge and versioned overlay", "partial",
            "Adopt the current vendor bundle and explicit default repairs. Deleted old leaves remain name/tuning compatibility obligations, not instructions to delete the new bundle.",
            ["Old-preset identity and normalized-setting migration beyond the 119 defaults", "Physical qualification of changed tuning"], ["resources/profiles/Flashforge.json"]),
        "other_profiles": feature("General upstream printer and filament distribution", "resources/profiles", "policy_selected",
            "Retain the full stable distribution instead of replaying removal of unrelated printers/materials. Every original deletion remains in the ledger.",
            ["Keep native profile-validation receipts for the packaged target"], ["resources/profiles/Custom.json", "resources/profiles/OrcaFilamentLibrary.json"]),
        "profile_updates": feature("Profile update provider and versioning", "upstream PresetUpdater plus explicit extension profile provider", "partial",
            "Use stable bundle versions. Do not replace the global host update URL with the historical vendor endpoint.",
            ["Explicit provider contract, provenance, version and rollback qualification"], ["src/slic3r/Utils/PresetUpdater.cpp"]),
        "localization": feature("Translation payloads and authoring tools", "upstream localization plus extension catalog", "partial",
            "Keep target languages. Port extension strings to its catalog; do not replay language removals or obsolete spreadsheet tools into the host.",
            ["Complete extension translations and locale UI checks"]),
        "build_release": feature("Build, packaging and CI", "upstream build with SDK and extension packaging jobs", "partial",
            "Build a Release host and distributable bindings through the target toolchain. Keep every original build/dependency obligation visible.",
            native + ["Installable package smoke tests and SDK artifact verification"], ["CMakeLists.txt", "src/slic3r/CMakeLists.txt"]),
        "native_widgets": feature("Vendor widgets and dialog presentation", "upstream widgets and extension Pages components", "open",
            "Do not port the entire vendor widget library into the core. Required workflows need explicit components and host behavior qualification.",
            ["Pages component behavior, keyboard access, focus, resizing and localization"]),
        "native_notifications": feature("Notifications, failures and support links", "upstream notifications plus extension status events", "partial",
            "Keep upstream notification facilities. The removed network-install notice is not an instruction to suppress host errors.",
            ["Error and cancellation presentation in actual host jobs"]),
        "comments_formatting": feature("Comments, formatting and version labels", "unchanged upstream implementation", "policy_selected",
            "Retain target formatting/comments. Historical producer compatibility is tracked separately in legacy_gcode.",
            ["Full source/build context remains part of the native release gate"]),
    }


def native_routes() -> dict[str, list[str]]:
    routes = {}

    def add(prefix, names, groups):
        for name in names.split():
            path = prefix + name
            if path in routes:
                raise LedgerError(f"duplicate explicit route: {path}")
            routes[path] = groups

    add("src/", "Orca-Flashforge.cpp Orca-Flashforge.hpp Orca-Flashforge_app_msvc.cpp OrcaSlicer.cpp OrcaSlicer.hpp OrcaSlicer_app_msvc.cpp", ["host_identity", "provider_dispatch"])
    add("src/", "BaseException.cpp", ["diagnostics"])
    add("src/", "hints/HintsToPot.cpp", ["localization", "host_identity"])
    add("src/", "nanosvg/nanosvg.h", ["svg_assets"])
    add("src/libslic3r/", "AppConfig.cpp AppConfig.hpp", ["saved_devices", "profile_updates", "host_identity"])
    add("src/libslic3r/", "Config.cpp", ["legacy_gcode"])
    add("src/libslic3r/", "Config.hpp Format/bbs_3mf.cpp", ["comments_formatting"])
    add("src/libslic3r/", "GCode.cpp GCode.hpp", ["gcode_metadata", "object_exclusion", "cut_placeholders", "preview_volume"])
    add("src/libslic3r/", "GCode/GCodeProcessor.cpp GCode/GCodeProcessor.hpp", ["legacy_gcode", "preview_volume"])
    add("src/libslic3r/", "GCode/PressureEqualizer.cpp", ["pressure_equalizer"])
    add("src/libslic3r/", "MeshBoolean.cpp", ["mesh_backend"])
    add("src/libslic3r/", "Model.cpp PlaceholderParser.cpp PrintBase.cpp libslic3r.h utils.cpp", ["host_identity"])
    add("src/libslic3r/", "PresetBundle.cpp PresetBundle.hpp", ["provider_dispatch", "flashforge_profiles"])
    add("src/libslic3r/", "Print.hpp", ["object_exclusion", "provider_dispatch"])
    add("src/libslic3r/", "PrintObject.cpp", ["support_simplification"])
    add("src/slic3r/", "Config/Snapshot.cpp Utils/Process.cpp", ["host_identity"])
    add("src/slic3r/Utils/", "CalibUtils.cpp", ["comments_formatting"])
    add("src/slic3r/Utils/", "MacDarkMode.mm", ["host_shell"])
    add("src/slic3r/Utils/", "PresetUpdater.cpp", ["profile_updates"])
    gui = "src/slic3r/GUI/"
    add(gui, "3DBed.cpp PartPlate.cpp", ["plate_render"])
    add(gui, "GUI_ObjectList.cpp", ["mesh_selection"])
    add(gui, "ObjectDataViewModel.cpp", ["bitmap_lifetime"])
    add(gui, "Field.cpp", ["comments_formatting"])
    add(gui, "AboutDialog.cpp AboutDialog.hpp DesktopIntegrationDialog.cpp DesktopIntegrationDialog.hpp DownloadProgressDialog.cpp GUI.cpp GUI_Init.cpp GUI_ObjectTable.cpp InstanceCheck.cpp KBShortcutsDialog.cpp ModelMall.cpp ParamsPanel.cpp PlateSettingsDialog.cpp PrintOptionsDialog.cpp PrivacyUpdateDialog.cpp PublishDialog.cpp RecenterDialog.cpp ReleaseNote.cpp RemovableDriveManagerMM.mm SavePresetDialog.cpp SendSystemInfoDialog.cpp StatusPanel.cpp UnsavedChangesDialog.cpp UpdateDialogs.cpp WebDownPluginDlg.cpp WebUserLoginDialog.cpp GCodeViewer.cpp", ["host_identity"])
    add(gui, "BBLTopbar.cpp BBLTopbar.hpp MainFrame.cpp MainFrame.hpp Notebook.cpp Notebook.hpp TabButton.cpp Tabbook.cpp TitleDialog.cpp TitleDialog.hpp", ["host_shell", "web_bridge"])
    add(gui, "BackgroundSlicingProcess.cpp", ["provider_dispatch", "object_exclusion"])
    add(gui, "BindDialog.cpp BindDialog.hpp Jobs/BindJob.cpp Jobs/BindJob.hpp Jobs/UnbindJob.cpp Jobs/UnbindJob.hpp UserManager.cpp", ["cloud_account", "device_selection"])
    add(gui, "Calibration.cpp CalibrationWizardPage.cpp CalibrationWizardPresetPage.cpp ConfigWizard.cpp", ["host_identity", "localization"])
    add(gui, "CalibrationPanel.cpp CalibrationPanel.hpp", ["device_telemetry", "device_selection"])
    add(gui, "ConnectPrinter.cpp ConnectPrinter.hpp SelectMachine.cpp SelectMachine.hpp", ["device_selection", "saved_devices", "lan_transport", "cloud_account"])
    add(gui, "DailyTips.cpp HintNotification.cpp NotificationManager.cpp NotificationManager.hpp NetworkTestDialog.cpp", ["native_notifications", "diagnostics"])
    add(gui, "Downloader.cpp Downloader.hpp", ["downloads", "model_services"])
    add(gui, "FFUtils.cpp FFUtils.hpp", ["device_telemetry", "material_station", "native_widgets"])
    add(gui, "GUI_App.cpp GUI_App.hpp", ["provider_dispatch", "cloud_account", "saved_devices", "web_bridge", "host_identity"])
    add(gui, "Jobs/Job.cpp Jobs/PrintJob.cpp Jobs/PrintJob.hpp", ["print_transfer", "fleet_jobs"])
    add(gui, "MediaFilePanel.cpp", ["host_identity", "timelapse"])
    add(gui, "MediaPlayCtrl.cpp MediaPlayCtrl.h wxMediaCtrl2.cpp wxMediaCtrl2.h wxMediaCtrl2.mm", ["camera", "timelapse"])
    add(gui, "Monitor.cpp Monitor.hpp", ["device_selection", "device_telemetry", "material_station", "camera"])
    add(gui, "MsgDialog.cpp MsgDialog.hpp", ["native_widgets", "native_notifications"])
    add(gui, "Plater.cpp Plater.hpp", ["model_import", "material_station", "print_transfer", "fleet_jobs", "provider_dispatch", "host_identity"])
    add(gui, "Preferences.cpp Preferences.hpp", ["host_identity", "localization", "model_services", "saved_devices"])
    add(gui, "AmsMappingPopup.cpp", ["material_station", "host_identity"])
    add(gui, "SendToPrinter.cpp SendToPrinter.hpp", ["print_transfer", "fleet_jobs", "material_station", "device_selection"])
    add(gui, "WebGuideDialog.cpp WebViewDialog.cpp", ["web_bridge", "host_identity"])
    return routes


FLASHFORGE_GROUPS = {
    "AmsMappingWidgets": ["material_station"],
    "MaterialStation": ["material_station", "heater_controls"],
    "ComCommand": ["lan_transport", "heater_controls", "remote_files", "timelapse"],
    "ComCommandQue": ["lan_transport"],
    "ComConnection": ["lan_transport", "device_telemetry"],
    "ComThreadPool": ["lan_transport"],
    "ComWanConn": ["cloud_transport", "cloud_account"],
    "DeviceData": ["device_telemetry", "material_station"],
    "DeviceFilterPopup": ["device_selection"],
    "DeviceListPanel": ["device_selection", "device_telemetry", "fleet_jobs"],
    "ExportLogs": ["diagnostics"], "FFDownloadTool": ["downloads"],
    "FFTextCtrl": ["native_widgets"], "FFTitleLessDialog": ["native_widgets"],
    "FFTransientWindow": ["native_widgets"],
    "FFWebViewPanel": ["web_bridge", "model_services", "cloud_account"],
    "FlashNetwork": ["lan_transport", "cloud_transport", "cloud_account", "model_services"],
    "FlashNetworkIntfc": ["lan_transport", "cloud_transport", "cloud_account", "model_services"],
    "FreeInDestructor": ["lan_transport"], "GuideWebPanel": ["web_bridge"],
    "LoginDialog": ["cloud_account"], "ModelApiDialog": ["model_services", "model_import"],
    "MultiComDef": ["device_telemetry", "lan_transport", "cloud_transport"],
    "MultiComEvent": ["device_telemetry", "lan_transport", "cloud_transport"],
    "MultiComHelper": ["device_telemetry", "lan_transport", "cloud_transport"],
    "MultiComMgr": ["lan_transport", "cloud_transport", "saved_devices", "cloud_account"],
    "MultiComUtils": ["device_telemetry", "lan_transport", "cloud_transport"],
    "MultiSendMgr": ["fleet_jobs", "print_transfer"],
    "PasswordCtrl": ["cloud_account", "native_widgets"],
    "PrintDevLocalFileDlg": ["remote_files", "print_transfer"],
    "PrinterCameraPanel": ["camera"], "PrinterErrorMsgDlg": ["device_telemetry", "device_selection"],
    "PrinterModelPanel": ["device_selection", "flashforge_profiles"],
    "PromoShareDlg": ["model_services"], "ReLoginDialog": ["cloud_account"],
    "SingleDeviceState": ["device_telemetry"], "Singleton": ["lan_transport"],
    "TimeLapseVideoPanel": ["timelapse"], "TimeLapseVideoPlayDlg": ["timelapse", "camera"],
    "UserNameCtrl": ["cloud_account", "native_widgets"],
    "VerifyCodeCtrl": ["cloud_account", "native_widgets"],
    "VideoDownloadErrorDlg": ["timelapse", "downloads"],
    "VideoFileOperatorMsgDlg": ["timelapse"], "WaitEvent": ["lan_transport"],
    "WanDevMaintainThd": ["cloud_transport", "cloud_account"],
    "WanDevSendGcodeThd": ["cloud_transport", "fleet_jobs", "print_transfer"],
    "WanDevTokenMgr": ["cloud_account"],
}


def route(row: dict, exact_native: dict[str, list[str]]) -> list[str]:
    path, category = row["path"], row["category"]
    if category == "native":
        if path in exact_native:
            return exact_native[path]
        if path.startswith("src/slic3r/GUI/FlashForge/"):
            stem = PurePosixPath(path).stem
            if stem in FLASHFORGE_GROUPS:
                return FLASHFORGE_GROUPS[stem]
        if path.startswith("src/slic3r/GUI/ConvertModel/tinygltf/"):
            return ["import_dependencies", "model_import"]
        if path.startswith("src/slic3r/GUI/ConvertModel/"):
            return ["model_import"]
        if path.startswith("src/slic3r/GUI/Widgets/"):
            stem = PurePosixPath(path).stem
            return ["heater_controls", "native_widgets"] if stem == "TempInput" else ["native_widgets", "host_shell"]
        raise LedgerError(f"unclassified native obligation: {path}")
    if category == "printer_profile":
        return ["flashforge_profiles"] if path == "resources/profiles/Flashforge.json" or path.startswith("resources/profiles/Flashforge/") else ["other_profiles"]
    if category == "build_or_ci":
        return ["build_release", "localization"] if "gettext" in path or "translat" in path or "locale" in path else ["build_release"]
    if category == "existing_test_change":
        return ["support_simplification"]
    if path.startswith("localization/") or path.startswith("resources/i18n/") or path.endswith(".mo") or path == "tools/convertionTrasnlate/convertion.py":
        return ["localization"]
    if path.startswith("resources/web/orca/"):
        return ["web_bridge", "camera"]
    if path.startswith("resources/web/homepage/") or path.startswith("resources/web/model/"):
        return ["web_bridge", "model_services"]
    if path.startswith("resources/web/"):
        return ["web_bridge"]
    if path == "resources/data/FLASHNETWORK7.DAT":
        return ["lan_transport", "cloud_transport"]
    if path.startswith("resources/images/"):
        name = PurePosixPath(path).name.lower()
        groups = ["native_widgets", "svg_assets"]
        if "orcaflashforge" in name.replace("-", "") or "orcaslicer" in name or name in {"splash_logo.svg", "studio_logo.svg"}:
            return ["host_identity"]
        for words, group in [
            (("model_", "api_", "promo_", "generate_"), "model_services"),
            (("video", "time_lapse"), "timelapse"), (("camera",), "camera"),
            (("slot", "material", "filament", "nozzle", "wire", "four_color"), "material_station"),
            (("login", "bind_", "access_code"), "cloud_account"),
            (("filelist", "file_list", "local_file"), "remote_files"),
            (("device_", "printer_", "monitor_"), "device_selection"),
        ]:
            if any(word in name for word in words):
                groups.append(group)
        return groups
    if path.startswith(("src/platform/", "flatpak/", "cmake/", "deps/")) or path in {"Build.PL", ".gitignore", "version.inc", "src/libslic3r/libslic3r_version.h.in"}:
        return ["build_release", "host_identity"]
    return ["host_identity"]


def build_ledger() -> tuple[dict, dict, dict]:
    baseline = read_input("original-baseline.json")
    scope = read_input("original-scope.json.gz")
    assessment = read_input("original-coverage-assessment.json.gz")
    original_map = read_input("original-tree-map.json.gz")
    if baseline["fork_commit"] != ORIGINAL or baseline["upstream_commit"] != OLD_TARGET:
        raise LedgerError("original baseline identities changed")
    if scope["eligible_for_rebase"] or scope["complete_execution_denominator"]:
        raise LedgerError("original incomplete scope was replaced")
    if assessment["status"] != "incomplete" or assessment["eligible_for_rebase"]:
        raise LedgerError("original assessment was replaced")
    by_scope = {item["path"]: item for item in scope["files"]}
    originals = original_map["rows"]
    if len(by_scope) != 7382 or len(originals) != 7382 or len({item["path"] for item in originals}) != 7382:
        raise LedgerError("original 7,382-path denominator changed or duplicated")
    target, target_info = tree_entries(UPSTREAM)
    casefold = defaultdict(list)
    for path in target:
        casefold[path.casefold()].append(path)
    groups, exact_native = feature_contracts(), native_routes()
    rows = []
    for original in originals:
        path = original["path"]
        frozen = by_scope.get(path)
        if frozen is None or (frozen["status"], frozen["category"]) != (original["original_status"], original["category"]):
            raise LedgerError(f"scope/map mismatch: {path}")
        if frozen["before"] != original["entries"]["base"] or frozen["after"] != original["entries"]["fork"]:
            raise LedgerError(f"original source identity mismatch: {path}")
        selected = sorted(set(route(original, exact_native)))
        if not selected or any(key not in groups for key in selected):
            raise LedgerError(f"invalid feature route: {path}")
        entry = target.get(path)
        rows.append({
            "path": path, "category": original["category"],
            "original_status": original["original_status"],
            "original_entries": original["entries"],
            "old_target_relationship": original["target_relationship"],
            "old_preflight_unmerged": original["same_path_preflight_unmerged"],
            "original_mode_or_kind_changes_present": original["mode_or_kind_changes_present"],
            "old_decision_dependencies": original["additional_decision_dependencies"],
            "old_namespace_hints": original["namespace_hints"],
            "old_correspondence_hints": original["rename_copy_correspondence_hints"],
            "stable_target_entry": entry,
            "stable_target_relationship": relationship(original["entries"]["base"], original["entries"]["fork"], entry),
            "stable_casefold_peers": sorted(peer for peer in casefold[path.casefold()] if peer != path),
            "feature_groups": selected, "destination_selected": True,
            "automatic_hunk_replay": False, "deletion_replayed": False,
            "original_obligation_discharged": False, "execution_parity_claimed": False,
        })
    rows.sort(key=lambda row: row["path"].encode("utf-8"))
    group_counts = Counter(group for row in rows for group in row["feature_groups"])
    for group, contract in groups.items():
        if group_counts[group] == 0:
            raise LedgerError(f"unused feature contract: {group}")
        contract["original_path_obligations"] = group_counts[group]
        absent = set(contract["upstream_evidence_paths"]) - target.keys()
        if absent:
            raise LedgerError(f"missing upstream source evidence: {sorted(absent)}")
        contract["upstream_source_identities"] = {path: target[path] for path in contract["upstream_evidence_paths"]}
    context = []
    for item in original_map["preflight_context_outside_scope"]:
        if item["path"] in by_scope:
            raise LedgerError("preflight context entered original denominator")
        context.append(dict(item, stable_target_entry=target.get(item["path"]),
                            in_original_obligation_denominator=False,
                            decision="keep stable upstream context; no original fork hunk exists at this path"))
    if len(context) != 82:
        raise LedgerError("original preflight context count changed")
    ledger = {
        "schema": "orca.flashforge-v253-path-destinations.v1",
        "immutable_input_decompressed_sha256": INPUT_HASHES,
        "original_trees": original_map["trees"], "stable_target": target_info,
        "original_gate_changed": False,
        "original_scope_eligible_for_rebase": scope["eligible_for_rebase"],
        "original_assessment": {
            "status": assessment["status"],
            "eligible_for_rebase": assessment["eligible_for_rebase"],
            "required_changed_line_percent": baseline["required_changed_line_percent"],
            "required_changed_branch_percent": baseline["required_changed_branch_percent"],
            "required_platforms": baseline["required_platforms"],
            "required_platforms_missing": assessment["required_platforms_missing"],
            "blocking_reasons": assessment["blocking_reasons"],
        },
        "original_execution_gate_discharged": False,
        "migration_fully_qualified": False, "new_merge_preflight_performed": False,
        "original_merge_preflight": original_map["preflight"],
        "feature_contracts_sha256": digest(json_bytes(groups)),
        "rows": rows, "preflight_context_outside_original_scope": context,
    }
    summary = {
        "schema": "orca.flashforge-v253-path-summary.v1",
        "original_obligations": len(rows),
        "original_status_counts": dict(sorted(Counter(row["original_status"] for row in rows).items())),
        "surviving_original_paths": sum(row["original_status"] != "D" for row in rows),
        "surviving_native_paths": sum(row["original_status"] != "D" and row["category"] == "native" for row in rows),
        "destination_selected_count": len(rows), "original_obligations_discharged": 0,
        "feature_contract_count": len(groups), "feature_membership_counts": dict(sorted(group_counts.items())),
        "feature_implementation_states": dict(sorted(Counter(group["implementation_state"] for group in groups.values()).items())),
        "stable_target_relationship_counts": dict(sorted(Counter(row["stable_target_relationship"] for row in rows).items())),
        "outside_scope_preflight_context_paths": len(context), "stable_target": target_info,
        "original_gate_changed": False, "migration_fully_qualified": False,
        "path_ledger_decompressed_sha256": digest(json_bytes(ledger)),
        "feature_contracts_sha256": digest(json_bytes(groups)),
        "limits": [
            "Feature memberships overlap; their counts do not sum to the path denominator.",
            "Path routing is not a claim that every hunk or behavior is implemented.",
            "Source presence, SDK tests, new host tests and original execution are distinct evidence.",
            "All original deletion, namespace, mode, correspondence and old preflight obligations remain available.",
            "The old 5,334-path conflict count is not a merge result for the new target.",
        ],
    }
    return ledger, groups, summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-ledger", action="store_true")
    args = parser.parse_args()
    ledger, groups, summary = build_ledger()
    outputs = {
        "path-decisions.json.gz": compressed(ledger),
        "feature-contracts.json": json_bytes(groups),
        "migration-summary.json": json_bytes(summary),
    }
    for name, data in outputs.items():
        path = HERE / name
        if args.write_ledger:
            path.write_bytes(data)
        elif name.endswith(".gz"):
            # Deflate encodings may vary across zlib versions. Canonical JSON,
            # not a platform-specific compressor result, is the contract.
            if gzip.decompress(path.read_bytes()) != gzip.decompress(data):
                raise LedgerError(f"stale generated ledger: {name}")
        elif path.read_bytes() != data:
            raise LedgerError(f"stale generated ledger: {name}")
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
