import ctypes
import ctypes.util
import mmap
import os
import numpy as np

DRM_DISPLAY_MODE_LEN = 32

class drmModeModeInfo(ctypes.Structure):
    _fields_ = [
        ("clock", ctypes.c_uint32),
        ("hdisplay", ctypes.c_uint16),
        ("hsync_start", ctypes.c_uint16),
        ("hsync_end", ctypes.c_uint16),
        ("htotal", ctypes.c_uint16),
        ("hskew", ctypes.c_uint16),
        ("vdisplay", ctypes.c_uint16),
        ("vsync_start", ctypes.c_uint16),
        ("vsync_end", ctypes.c_uint16),
        ("vtotal", ctypes.c_uint16),
        ("vscan", ctypes.c_uint16),
        ("vrefresh", ctypes.c_uint32),
        ("flags", ctypes.c_uint32),
        ("type", ctypes.c_uint32),
        ("name", ctypes.c_char * DRM_DISPLAY_MODE_LEN)
    ]

class drmModeRes(ctypes.Structure):
    _fields_ = [
        ("count_fbs",        ctypes.c_int),
        ("fb_id_ptr",        ctypes.POINTER(ctypes.c_uint32)),
        ("count_crtcs",      ctypes.c_int),
        ("crtc_id_ptr",      ctypes.POINTER(ctypes.c_uint32)),
        ("count_connectors", ctypes.c_int),
        ("connector_id_ptr", ctypes.POINTER(ctypes.c_uint32)),
        ("count_encoders",   ctypes.c_int),
        ("encoder_id_ptr",   ctypes.POINTER(ctypes.c_uint32)),
        ("min_width",        ctypes.c_uint32),
        ("max_width",        ctypes.c_uint32),
        ("min_height",       ctypes.c_uint32),
        ("max_height",       ctypes.c_uint32),
    ]

class drmModeConnector(ctypes.Structure):
    _fields_ = [
        ("connector_id", ctypes.c_uint32),
        ("encoder_id", ctypes.c_uint32),
        ("connector_type", ctypes.c_uint32),
        ("connector_type_id", ctypes.c_uint32),
        ("connection", ctypes.c_uint32),
        ("mmWidth", ctypes.c_uint32),
        ("mmHeight", ctypes.c_uint32),
        ("subpixel", ctypes.c_uint32),
        ("count_modes", ctypes.c_uint32),
        ("modes", ctypes.POINTER(drmModeModeInfo)),
        ("count_props", ctypes.c_uint32),
        ("props", ctypes.POINTER(ctypes.c_uint32)),
        ("prop_values", ctypes.POINTER(ctypes.c_uint64)),
        ("count_encoders", ctypes.c_uint32),
        ("encoders", ctypes.POINTER(ctypes.c_uint32)),
    ]

class drmModeEncoder(ctypes.Structure):
    _fields_ = [
        ("encoder_id", ctypes.c_uint32),
        ("encoder_type", ctypes.c_uint32),
        ("crtc_id", ctypes.c_uint32),
        ("possible_crtcs", ctypes.c_uint32),
        ("possible_clones", ctypes.c_uint32),
    ]

class drmModeCrtc(ctypes.Structure):
    _fields_ = [
        ("crtc_id", ctypes.c_uint32),
        ("buffer_id", ctypes.c_uint32),
        ("x", ctypes.c_uint32),
        ("y", ctypes.c_uint32),
        ("width", ctypes.c_uint32),
        ("height", ctypes.c_uint32),
        ("mode_valid", ctypes.c_int),
        ("mode", drmModeModeInfo),
        ("gamma_size", ctypes.c_int),
    ]

# -- kernel ioctl structs (include/uapi/drm/drm_mode.h) ----------------------
# Older libdrm releases have no dumb-buffer wrappers, so these
# go through drmIoctl.  Sizes are fixed by the kernel ABI: 32, 16 and 4 bytes.

class _CreateDumb(ctypes.Structure):
    _fields_ = [("height", ctypes.c_uint32), ("width", ctypes.c_uint32),
                ("bpp", ctypes.c_uint32), ("flags", ctypes.c_uint32),
                ("handle", ctypes.c_uint32), ("pitch", ctypes.c_uint32),
                ("size", ctypes.c_uint64)]

class _MapDumb(ctypes.Structure):
    _fields_ = [("handle", ctypes.c_uint32), ("pad", ctypes.c_uint32),
                ("offset", ctypes.c_uint64)]

class _DestroyDumb(ctypes.Structure):
    _fields_ = [("handle", ctypes.c_uint32)]


def _IOWR(nr, struct):
    # Generic Linux _IOC encoding: dir(2) | size(14) | type(8) | nr(8).
    # Valid on x86, x86_64, arm, aarch64 and riscv; mips, powerpc, sparc and
    # alpha encode the direction bits differently and are not supported.
    return (3 << 30) | (ctypes.sizeof(struct) << 16) | (ord('d') << 8) | nr

DRM_IOCTL_MODE_CREATE_DUMB  = _IOWR(0xB2, _CreateDumb)
DRM_IOCTL_MODE_MAP_DUMB     = _IOWR(0xB3, _MapDumb)
DRM_IOCTL_MODE_DESTROY_DUMB = _IOWR(0xB4, _DestroyDumb)

DRM_MODE_CONNECTED = 1


_LIBDRM_HINT = (
    "Install the libdrm runtime: libdrm2 (Debian/Ubuntu/Raspberry Pi OS) "
    "or libdrm (Fedora/Arch).\n"
    "FBDisplay and DBDisplay do not need it and still work."
)


def _load_libdrm():
    """Load the system libdrm and declare the calls DRMDisplay makes."""
    names = ["libdrm.so.2", "libdrm.so"]
    found = ctypes.util.find_library("drm")
    if found:
        names.append(found)
    lib = None
    for name in names:
        try:
            lib = ctypes.CDLL(name, use_errno=True)
            break
        except OSError:
            continue
    if lib is None:
        raise RuntimeError(f"libdrm could not be loaded.\n{_LIBDRM_HINT}")

    P = ctypes.POINTER
    u32 = ctypes.c_uint32
    sigs = {
        "drmIoctl":              (ctypes.c_int, [ctypes.c_int, ctypes.c_ulong, ctypes.c_void_p]),
        "drmModeGetResources":   (P(drmModeRes), [ctypes.c_int]),
        "drmModeFreeResources":  (None, [P(drmModeRes)]),
        "drmModeGetConnector":   (P(drmModeConnector), [ctypes.c_int, u32]),
        "drmModeFreeConnector":  (None, [P(drmModeConnector)]),
        "drmModeGetEncoder":     (P(drmModeEncoder), [ctypes.c_int, u32]),
        "drmModeFreeEncoder":    (None, [P(drmModeEncoder)]),
        "drmModeGetCrtc":        (P(drmModeCrtc), [ctypes.c_int, u32]),
        "drmModeFreeCrtc":       (None, [P(drmModeCrtc)]),
        "drmModeAddFB":          (ctypes.c_int, [ctypes.c_int, u32, u32, ctypes.c_uint8,
                                                 ctypes.c_uint8, u32, u32, P(u32)]),
        "drmModeRmFB":           (ctypes.c_int, [ctypes.c_int, u32]),
        "drmModeSetCrtc":        (ctypes.c_int, [ctypes.c_int, u32, u32, u32, u32,
                                                 P(u32), ctypes.c_int, P(drmModeModeInfo)]),
        "drmModeDirtyFB":        (ctypes.c_int, [ctypes.c_int, u32, ctypes.c_void_p, u32]),
    }
    for fn, (restype, argtypes) in sigs.items():
        f = getattr(lib, fn)
        f.restype = restype
        f.argtypes = argtypes
    return lib


def _os_error(what):
    e = ctypes.get_errno()
    return RuntimeError(f"{what}: {os.strerror(e)} (errno {e})")


class DRMDisplay:
    """Show RGBA numpy frames on a DRM/KMS output.

    Talks to the system libdrm through ctypes; nothing is compiled at install
    time.  The framebuffer is a kernel "dumb" buffer, mapped once into this
    process: frames are copied into it with a numpy slice assignment.
    """

    def __init__(self, device="/dev/dri/card0", width=None, height=None):
        self.fd = -1
        self.res = self.conn = self.enc = self.crtc = None
        self.fb_id = 0
        self.handle = 0
        self._mm = None
        self._fb = None

        self.lib = _load_libdrm()

        try:
            self.fd = os.open(device, os.O_RDWR | os.O_CLOEXEC)
        except OSError as exc:
            raise RuntimeError(f"Failed to open device {device}: {exc.strerror}") from exc
        print("Opened DRM device:", device)

        self.res = self.lib.drmModeGetResources(self.fd)
        if not self.res:
            self.res = None
            self.cleanup()
            raise RuntimeError("Failed to get DRM resources")

        res = self.res.contents
        for i in range(res.count_connectors):
            c = self.lib.drmModeGetConnector(self.fd, res.connector_id_ptr[i])
            if not c:
                continue
            if c.contents.connection == DRM_MODE_CONNECTED:
                self.conn = c
                break
            self.lib.drmModeFreeConnector(c)
        if not self.conn:
            self.cleanup()
            raise RuntimeError("No connected connector found")

        self.enc = self.lib.drmModeGetEncoder(self.fd, self.conn.contents.encoder_id)
        if not self.enc:
            self.enc = None
            self.cleanup()
            raise RuntimeError("Failed to get encoder")

        self.crtc = self.lib.drmModeGetCrtc(self.fd, self.enc.contents.crtc_id)
        if not self.crtc:
            self.crtc = None
            self.cleanup()
            raise RuntimeError("Failed to get CRTC")

        # -- mode selection ---------------------------------------------------
        # Read all modes the connector advertises and pick the best one.
        #
        # Priority when width/height are given (custom LCD override):
        #   1. Exact match in connector mode list
        #   2. Fall back to preferred/first connector mode and warn
        #
        # Priority when width/height are None (auto from driver):
        #   1. Mode flagged DRM_MODE_TYPE_PREFERRED
        #   2. First mode in the list (drivers usually sort by preference)
        #   3. If no modes at all: raise a clear error
        DRM_MODE_TYPE_PREFERRED = 1 << 3

        conn = self.conn.contents
        n_modes = conn.count_modes
        modes = [conn.modes[i] for i in range(n_modes)]

        print(f"Connector reports {n_modes} mode(s):")
        for m in modes:
            flag = " [preferred]" if m.type & DRM_MODE_TYPE_PREFERRED else ""
            print(f"  {m.hdisplay}x{m.vdisplay}@{m.vrefresh}{flag} ({m.name.decode()})")

        selected_mode = None

        if width is not None and height is not None:
            # User explicitly requested a size — try to find an exact match.
            for m in modes:
                if m.hdisplay == width and m.vdisplay == height:
                    selected_mode = m
                    print(f"Mode matched requested size {width}x{height}")
                    break
            if selected_mode is None and modes:
                # No exact match — fall back to the preferred/first mode.
                # DRM requires the framebuffer to be at least as large as the
                # active mode, so we override width/height to the mode size.
                for m in modes:
                    if m.type & DRM_MODE_TYPE_PREFERRED:
                        selected_mode = m
                        break
                if selected_mode is None:
                    selected_mode = modes[0]
                print(
                    f"Warning: no connector mode for {width}x{height}. "
                    f"Switching to {selected_mode.hdisplay}x{selected_mode.vdisplay}."
                )
                width  = selected_mode.hdisplay
                height = selected_mode.vdisplay
        else:
            # Auto: use preferred mode or first available.
            for m in modes:
                if m.type & DRM_MODE_TYPE_PREFERRED:
                    selected_mode = m
                    break
            if selected_mode is None and modes:
                selected_mode = modes[0]
            if selected_mode is None:
                self.cleanup()
                raise RuntimeError(
                    "Connector reports no modes. "
                    "Pass width= and height= explicitly for custom LCD panels."
                )
            width  = selected_mode.hdisplay
            height = selected_mode.vdisplay
            print(f"Auto-selected mode {width}x{height}@{selected_mode.vrefresh}")

        self._mode = selected_mode  # keep alive for ctypes pointer

        # -- framebuffer + CRTC -----------------------------------------------
        try:
            self._create_framebuffer(width, height)
        except RuntimeError:
            self.cleanup()
            raise
        print(f"Framebuffer: {self.screen_width}x{self.screen_height}")

        conn_id = ctypes.c_uint32(conn.connector_id)
        if self.lib.drmModeSetCrtc(
            self.fd, self.crtc.contents.crtc_id, self.fb_id, 0, 0,
            ctypes.byref(conn_id), 1, ctypes.byref(self._mode),
        ) != 0:
            err = _os_error("Failed to set CRTC")
            self.cleanup()
            raise err

    def _create_framebuffer(self, width, height):
        create = _CreateDumb(width=width, height=height, bpp=32)
        if self.lib.drmIoctl(self.fd, DRM_IOCTL_MODE_CREATE_DUMB, ctypes.byref(create)) != 0:
            raise _os_error("DRM_IOCTL_MODE_CREATE_DUMB")
        self.handle = create.handle
        self.pitch = create.pitch
        self.size = create.size
        self.screen_width = create.width
        self.screen_height = create.height

        fb_id = ctypes.c_uint32(0)
        if self.lib.drmModeAddFB(self.fd, create.width, create.height, 24, 32,
                                 create.pitch, create.handle, ctypes.byref(fb_id)) != 0:
            raise _os_error("drmModeAddFB")
        self.fb_id = fb_id.value

        map_req = _MapDumb(handle=create.handle)
        if self.lib.drmIoctl(self.fd, DRM_IOCTL_MODE_MAP_DUMB, ctypes.byref(map_req)) != 0:
            raise _os_error("DRM_IOCTL_MODE_MAP_DUMB")
        self._mm = mmap.mmap(self.fd, create.size, mmap.MAP_SHARED,
                             mmap.PROT_READ | mmap.PROT_WRITE, offset=map_req.offset)
        # A (H, W, 4) view onto the mapped buffer; rows are `pitch` bytes apart,
        # which can be wider than width * 4.
        self._fb = np.ndarray((create.height, create.width, 4), dtype=np.uint8,
                              buffer=self._mm, strides=(create.pitch, 4, 1))
        self._fb[:] = 0

    @staticmethod
    def _validate_frame(data, name="frame"):
        if not isinstance(data, np.ndarray):
            raise TypeError(f"{name} must be a numpy ndarray")
        if data.ndim != 3 or data.shape[2] != 4:
            raise ValueError(f"{name} must be shape (H, W, 4), got {data.shape}")
        if data.dtype != np.uint8:
            raise ValueError(f"{name} must be dtype uint8, got {data.dtype}")

    def clear(self):
        self._fb[:] = 0
        self.lib.drmModeDirtyFB(self.fd, self.fb_id, None, 0)

    def send_full_image(self, data):
        self._validate_frame(data)
        if data.shape[:2] != self._fb.shape[:2]:
            raise ValueError(
                f"frame is {data.shape[1]}x{data.shape[0]}, "
                f"screen is {self.screen_width}x{self.screen_height}"
            )
        self._fb[:] = data
        self.lib.drmModeDirtyFB(self.fd, self.fb_id, None, 0)

    def send_partial_image(self, data, x, y):
        self._validate_frame(data, "partial frame")
        height, width, _ = data.shape
        if x < 0 or y < 0 or x + width > self.screen_width or y + height > self.screen_height:
            raise ValueError(
                f"partial image [{x}:{x+width}, {y}:{y+height}] out of bounds "
                f"for screen {self.screen_width}x{self.screen_height}"
            )
        self._fb[y:y + height, x:x + width] = data
        self.lib.drmModeDirtyFB(self.fd, self.fb_id, None, 0)

    def cleanup(self):
        fd = getattr(self, 'fd', -1)
        if fd < 0:
            return
        lib = self.lib

        # 1. Restore the CRTC to what it was before we took over
        if self.crtc and self.conn:
            old = self.crtc.contents
            if old.mode_valid:
                cid = ctypes.c_uint32(self.conn.contents.connector_id)
                lib.drmModeSetCrtc(fd, old.crtc_id, old.buffer_id, old.x, old.y,
                                   ctypes.byref(cid), 1, ctypes.byref(old.mode))
            else:
                lib.drmModeSetCrtc(fd, old.crtc_id, 0, 0, 0, None, 0, None)

        # 2. Unmap.  The numpy view holds an export on the mmap, so drop it first.
        self._fb = None
        if self._mm is not None:
            self._mm.close()
            self._mm = None

        # 3. Remove the framebuffer object and destroy the dumb buffer
        if self.fb_id:
            lib.drmModeRmFB(fd, self.fb_id)
            self.fb_id = 0
        if self.handle:
            lib.drmIoctl(fd, DRM_IOCTL_MODE_DESTROY_DUMB,
                         ctypes.byref(_DestroyDumb(handle=self.handle)))
            self.handle = 0

        # 4. Free libdrm mode objects
        if self.crtc:
            lib.drmModeFreeCrtc(self.crtc)
            self.crtc = None
        if self.enc:
            lib.drmModeFreeEncoder(self.enc)
            self.enc = None
        if self.conn:
            lib.drmModeFreeConnector(self.conn)
            self.conn = None
        if self.res:
            lib.drmModeFreeResources(self.res)
            self.res = None

        # 5. Close the device FD last
        os.close(fd)
        self.fd = -1

    def close(self):
        self.cleanup()

    def __del__(self):
        self.cleanup()

if __name__ == "__main__":
    drm_display = DRMDisplay(device="/dev/dri/card0")
    print("DRM Display initialized successfully")

    test_image = np.zeros((drm_display.screen_height, drm_display.screen_width, 4), dtype=np.uint8)
    test_image[:, :, 2] = 255  # XRGB8888 little-endian: byte 2 is red
    drm_display.send_full_image(test_image)
    print("Sent full image to display")
