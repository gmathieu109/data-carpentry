import argparse
import os

import xarray as xr
import cartopy.crs as ccrs
import matplotlib.pyplot as plt
import numpy as np
import cmocean
import logging
import cmdline_provenance as cmdprov


def convert_pr_units(da):
    """Convert kg m-2 s-1 to mm day-1."""
    da.data = da.data * 86400
    da.attrs["units"] = "mm/day"
    assert da.data.min() >= 0.0, "There is at least one negative precipitation value"
    assert da.data.max() < 2000, "There is a precipitation value/s > 2000 mm/day"
    return da


def apply_mask(da, sftlf_file, realm):
    """Mask ocean or land using a sftlf (land surface fraction) file."""
    ds = xr.open_dataset(sftlf_file)

    # Vérifie la variable sftlf
    if 'sftlf' in ds:
        sftlf = ds['sftlf']
    else:
        sftlf = list(ds.data_vars.values())[0]

    # Interpolation pour matcher la grille de da
    sftlf_interp = sftlf.interp(lat=da.lat, lon=da.lon, method="nearest")

    if realm.lower() == 'land':
        masked_da = da.where(sftlf_interp <= 50)
    elif realm.lower() == 'ocean':
        masked_da = da.where(sftlf_interp > 50)
    else:
        raise ValueError("Le paramètre 'realm' doit être 'land' ou 'ocean'.")

    return masked_da


def create_plot(clim, model, season, gridlines=False, levels=None):
    """Plot the precipitation climatology."""

    if not levels:
        levels = np.arange(0, 13.5, 1.5)

    fig = plt.figure(figsize=[12, 5])
    ax = fig.add_subplot(111, projection=ccrs.PlateCarree(central_longitude=180))

    clim.sel(season=season).plot.contourf(
        ax=ax,
        levels=levels,
        extend="max",
        transform=ccrs.PlateCarree(),
        cbar_kwargs={"label": clim.units},
        cmap=cmocean.cm.haline_r
    )

    ax.coastlines()
    if gridlines:
        gl = ax.gridlines(draw_labels=True)
        gl.top_labels = False
        gl.right_labels = False

    plt.title(f"{model} precipitation climatology ({season})")
    return fig  # On retourne la figure pour savefig()

def get_log_and_key(pr_file, history_attr, plot_type):
    """Get key and command line log for image metadata.
   
    Different image formats allow different metadata keys.
   
    Args:
      pr_file (str): Input precipitation file
      history_attr (str): History attribute from pr_file
      plot_type (str): File format for output image
   
    """
    
    valid_keys = {"png": "History",
                  "pdf": "Title",
                  "eps": "Creator",
                  "ps" : "Creator",
    }
    if plot_type in valid_keys.keys():
        log_key = valid_keys[plot_type]
    else:
        raise ValueError(f"Image format not one of: {*[*valid_keys],}")
    new_log = cmdprov.new_log(infile_logs={pr_file: history_attr})
   
    return log_key, new_log


def main(inargs):
    "Run the main program logic."
    
    log_lev = logging.INFO if inargs.verbose else logging.WARNING # Set logging level
    logging.basicConfig(level=log_lev, filename=inargs.logfile) # Configure logging

    ds = xr.open_dataset(inargs.pr_file)
    clim = ds["pr"].groupby("time.season").mean("time", keep_attrs=True)
    
    try:
        input_units = clim.attrs["units"]
    except KeyError:
        raise KeyError(f"Precipitation variable in {inargs.pr_file} must have a units attribute")

    if input_units == "kg m-2 s-1":
        clim = convert_pr_units(clim)
        logging.info("Units converted from kg m-2 s-1 to mm/day")
    elif input_units == "mm/day":
        pass
    else:
        raise ValueError("""Input units are not 'kg m-2 s-1' or 'mm/day'""")

    if inargs.mask:
        sftlf_file, realm = inargs.mask
        clim = apply_mask(clim, sftlf_file, realm)

    fig = create_plot(
        clim,
        ds.attrs.get("source_id", "Model"),
        inargs.season,
        gridlines=inargs.gridlines,
        levels=inargs.cbar_levels
    )

    # Crée le dossier de sortie si nécessaire
    outdir = os.path.dirname(inargs.output_file)
    if outdir:
        os.makedirs(outdir, exist_ok=True)

    image_format = inargs.output_file.split(".")[-1]
    if image_format != "png":
        raise ValueError("Output file must have the PNG image file extension .png")
    new_log = cmdprov.new_log(infile_logs={inargs.pr_file: ds.attrs["history"]})

    log_key, new_log = get_log_and_key(
    inargs.pr_file,
    ds.attrs["history"],
    inargs.output_file.split(".")[-1],
    )
    plt.savefig(
        inargs.output_file,
        metadata={log_key: new_log},
        dpi=200,
        bbox_inches="tight",
        facecolor="white",
    )
    plt.show()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Plot the precipitation climatology for a given season."
    )

    parser.add_argument("pr_file", type=str, help="Precipitation data file")
    parser.add_argument("season", type=str, help="Season to plot (DJF, MAM, JJA, SON)")
    parser.add_argument("output_file", type=str, help="Output file name")

    parser.add_argument(
        "--gridlines",
        action="store_true",
        default=False,
        help="Include gridlines on the plot"
    )
    parser.add_argument(
        "--cbar_levels",
        type=float,
        nargs="*",
        default=None,
        help="List of levels / tick marks for the colorbar"
    )
    parser.add_argument(
        "--mask",
        type=str,
        nargs=2,
        metavar=("SFTLF_FILE", "REALM"),
        default=None,
        help="Provide sftlf file and realm to mask ('land' or 'ocean')"
    )
    parser.add_argument(
    "-v",
    "--verbose",
    action="store_true",
    default=False,
    help="Change the minimum logging reporting level from WARNING (default) to INFO",
    )
    parser.add_argument(
    "--logfile",
    type=str,
    default=None,
    help="Name of log file (by default logging information is printed to the screen)",
    )

    args = parser.parse_args()
    main(args)



## Pour lancer le programme depuis la ligne de commande (powershell):  python plot_precipitation_climatology.py data/pr_Amon_ACCESS-CM2_historical_r1i1p1f1_gn_201001-201412.nc JJA output\pr_Amon_ACCESS-CM2_historical_r1i1p1f1_gn_201001-201412-JJA-clim_land-mask.png --mask data/sftlf_fx_ACCESS-CM2_historical_r1i1p1f1_gn.nc ocean

#Cela enregistre la figure dans le dossier "output\" avec le masque océan appliqué.
