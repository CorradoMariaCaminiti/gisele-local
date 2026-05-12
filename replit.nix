{ pkgs }: {
  deps = [
    pkgs.python311
    pkgs.python311Packages.pip
    pkgs.gdal
    pkgs.geos
    pkgs.proj
    pkgs.libspatialindex
    pkgs.glibcLocales
  ];

  env = {
    LD_LIBRARY_PATH = "${pkgs.stdenv.cc.cc.lib}/lib:${pkgs.gdal}/lib:${pkgs.geos}/lib:${pkgs.proj}/lib:${pkgs.libspatialindex}/lib";
    PROJ_LIB = "${pkgs.proj}/share/proj";
    GDAL_DATA = "${pkgs.gdal}/share/gdal";
  };
}
