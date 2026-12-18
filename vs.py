# sysfs_mount = Unit.new(
#     name="sysfs_mount",
#     requires=[
#         CallEmbeddedUnit(
#             "/calls/entities/exposeEntity",
#             {
#                 "entity": "/physical/storage/uuid=1234-5678-90ab-cdef",
#                 "permissions": "/iam/roles/io/read,raw=yes",
#             },
#         )
#     ],
#     body=CallEmbeddedUnit(
#         "/calls/entities/mountEntity",
#         {
#             "entity": "/physical/storage/uuid=1234-5678-90ab-cdef",
#             "mountPoint": "/system",
#         },
#     ),
# )

# target = Unit.new(name="system", requires=[sysfs_mount])
# reach(target)

# import OS.osd as osd
# import OS.osd.entites as osd_entities
# import OS.osd.permissions as osd_permissions
# from OS.osd.storage.filesystems import getFilesystemProvider


# @osd.unit(
#     "mounts/system",
#     requires=[
#         osd_permissions.SDK.InvokeCall("osd/entities/getEntity"),
#         osd_permissions.SDK.InvokeCall("osd/entities/mountEntity"),
#         osd_permissions.SDK.InvokeCall("osd/storage/filesystems/getFilesystemProvider"),
#     ],
# )
# def system_mount(ctx):
#     stab = ctx.etc().stab.parse()
#     for entry in stab:
#         provider = getFilesystemProvider(entry.fs_type)
#         entity = osd_entities.getEntity(entry.block_device)
#         osd_entities.mountEntity(entity, entry.mount_point, mount_provider=provider)
#     ctx.unit().set_status("ok")


# @osd.unit("system", requires=[system_mount])
# def system(ctx):
#     ctx.unit().set_status("ok")


from random import randint, uniform
from time import sleep


def bytes2human(n: float) -> str:
    """
    Convert bytes to human-readable format
    """
    symbols = ("K", "M", "G", "T", "P", "E", "Z", "Y")
    prefix = {}
    for i, s in enumerate(symbols):
        prefix[s] = 1 << (i + 1) * 10
    for s in reversed(symbols):
        if n >= prefix[s]:
            value = float(n) / prefix[s]
            return f"{value:.1f}{s}"
    return f"{n}B"


AVG_SIZE_PER_OBJECT = 30 * 1024  # 30 KiB
TAR_METADATA_OVERHEAD = 512  # 512 bytes
COMPRESSED_PERCENTAGE_RATE = 0.5  # 50% compression
TOTAL_OBJECTS_PER_FILE = 1000000
TOTAL_NUMBER_OF_FILES_PER_ARCHIVE = 500000
TOTAL_ARCHIVES_IN_BUCKET = 10000
FILENAME_FORMAT = "part-{}.tar.zst"

archives = []
for i in range(TOTAL_ARCHIVES_IN_BUCKET):
    total_objects_per_file = randint(
        TOTAL_OBJECTS_PER_FILE // 4, TOTAL_OBJECTS_PER_FILE * 2
    )
    total_files = randint(
        TOTAL_NUMBER_OF_FILES_PER_ARCHIVE // 4, TOTAL_NUMBER_OF_FILES_PER_ARCHIVE * 2
    )
    archive_name = FILENAME_FORMAT.format(i)
    total_objects_in_single_archive = total_objects_per_file * total_files
    print(
        f"Generating archive ({total_objects_per_file=}, {total_files=}):", archive_name
    )
    total_size_for_single_file = total_objects_per_file * randint(
        AVG_SIZE_PER_OBJECT // 4, AVG_SIZE_PER_OBJECT
    )
    total_size_for_archive = (
        total_size_for_single_file + TAR_METADATA_OVERHEAD
    ) * total_files
    total_size_for_archive = int(total_size_for_archive * COMPRESSED_PERCENTAGE_RATE)
    archives.append((archive_name, total_size_for_archive, total_objects_in_single_archive))
total_size = sum(size for _, size, _ in archives)
for archive_name, size, total_objects in archives:
    print(
        f"Archive: {archive_name}, Size: {bytes2human(size)} ({size} bytes), Total Objects: {total_objects}"
    )
print(
    f"Generated {len(archives)} archives with total size: {bytes2human(total_size)}"
)
print("All total objects in bucket:", sum(total_objects for _, _, total_objects in archives))


# downloaded = 0
# while True:
#     print(f"Downloading: {bytes2human(downloaded)} ({downloaded} bytes)")
#     downloaded += randint(1024, 1024**3)
#     sleep(uniform(0, 0.25))
# # print()
