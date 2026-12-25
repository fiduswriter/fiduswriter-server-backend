from pathlib import Path

from django.core.files import File
from django.db import migrations

from style.presets import PRESETS, style_contents


def add_presets(apps, schema_editor):
    """Create the four Design-5 document style presets.

    Fresh installations get them from the fixture; existing installations
    get them here.
    """
    DocumentStyle = apps.get_model("style", "DocumentStyle")
    DocumentStyleFile = apps.get_model("style", "DocumentStyleFile")
    DocumentTemplate = apps.get_model("document", "DocumentTemplate")

    template = DocumentTemplate.objects.filter(user=None).first()
    if template is None:
        # No shared template to attach the styles to.
        return

    for preset in PRESETS:
        if DocumentStyle.objects.filter(
            document_template=template, slug=preset["slug"]
        ).exists():
            continue
        style = DocumentStyle.objects.create(
            title=preset["title"],
            slug=preset["slug"],
            contents=style_contents(preset["display"], preset["text"]),
            document_template=template,
        )
        for filename in _filenames(preset):
            _add_file(DocumentStyleFile, style, filename)


def _filenames(preset):
    """The font files a preset uses."""
    from style.presets import font_faces

    _, display_files = font_faces(preset["display"])
    _, text_files = font_faces(preset["text"])
    return display_files + text_files


def _add_file(DocumentStyleFile, style, filename):
    """Register a font file of a preset.

    The file is copied from the bundled fixtures so that the exporter can
    embed it.
    """
    path = (
        Path(__file__).resolve().parent.parent
        / "fixtures"
        / "media"
        / "style-files"
        / filename
    )
    if not path.exists():
        return
    dsf = DocumentStyleFile(style=style, filename=filename)
    with path.open("rb") as font_file:
        dsf.file.save(filename, File(font_file))
    dsf.save()


def remove_presets(apps, schema_editor):
    DocumentStyle = apps.get_model("style", "DocumentStyle")
    DocumentTemplate = apps.get_model("document", "DocumentTemplate")
    template = DocumentTemplate.objects.filter(user=None).first()
    if template is None:
        return
    DocumentStyle.objects.filter(
        document_template=template,
        slug__in=[preset["slug"] for preset in PRESETS],
    ).delete()


class Migration(migrations.Migration):
    dependencies = [("style", "0004_jetbrains_mono_source_sans_400")]

    operations = [migrations.RunPython(add_presets, remove_presets)]
