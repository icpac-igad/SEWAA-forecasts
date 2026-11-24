// Weekly (7-day, S2S) forecasts on the View Forecasts page.
//
// Picking "Weekly (7-day)" in the Accumulation Period dropdown calls WeeklyForecasts.show()
// (see modelSelect in testScript.js): the cGAN map controls and maps are swapped for the
// weekly controls and one histogram per region, like upstream's s2s viewer
// (interface/view_forecasts/js/S2S.js). Everything lives in this object so its names don't
// clash with testScript.js's globals. Needs plotForecastsMin.js and s2sCounts.js.
//
// The data are written by `run_forecast.py --accumulation 7d` (Cloud Run job
// cgan-jobs-s2s-7d) to the IMERG data folder: counts_s2s/<year>/<date>_histogram_<mask>_<N>wklead.nc
// plus available_dates.json and region_config.json.

const WeeklyForecasts = {
	// Regions of the weekly forecasts by country, as in the forecast files
	regions: {
		"Ethiopia": ["Amhara", "Beneshangul Gumu", "Oromia, Addis Ababa & Hareri",
			"Somali & Dire Dawa", "Gambela & SNNPR", "Afar & Tigray"],
		"Kenya": ["Marsabit", "Mandera", "Wajir", "Samburu", "Isiolo", "Kajiado",
			"Tana River, Kilifi & Mombasa", "Garissa & Lamu", "Turkana, Trans Nzoia & West Pokot",
			"Western Kenya", "Central Kenya including Nairobi", "Kwale & Taita Taveta"],
		"Rwanda": ["Rwanda"],
		"Uganda": ["Northern Region", "Eastern Region", "Central Region", "Western Region"],
	},

	active: false,
	initialised: false,
	regionName: "Rwanda",
	maxRain: 30,			// Rainfall threshold in mm/week
	probability: 0.95,		// Between 0 and 1
	regionMaskName: "admin1_merged_KeEtRwUg_region_masks_1x1_bool",
	availableDates: null,
	leadWeeks: [],
	forecast: null,			// s2sCountsData of the selected week
	dateLoadNumber: Math.floor(Math.random() * 10000),	// Stops available_dates.json being cached

	// The weekly forecasts are calibrated against IMERG, so they sit in the IMERG data
	// folder: /data/counts_s2s/, or the bucket's interface/imerg/counts_s2s/ when the page
	// reads the bucket directly (Dataset_Source_URL, as in testScript.js getDataPrefix()).
	dataDir() {
		return (window.Dataset_Source_URL
			? window.Dataset_Source_URL + "imerg/"
			: (window.Data_Source_URL || "/data/")) + "counts_s2s";
	},

	// Hide the cGAN map controls and maps and show the weekly ones (or the reverse)
	setVisible(weekly) {
		this.active = weekly;
		for (const id of ["cganControls", "explanationToggle", "mapExplanationText", "plotsContainer"]) {
			const el = document.getElementById(id);
			if (el) {
				el.style.display = weekly ? "none" : "";
			}
		}
		if (!weekly) {
			// Let showExplanation() decide whether the explanation panel is shown
			document.getElementById("mapExplanationText").style.display =
				document.getElementById("showExplanation").checked ? "block" : "none";
		}
		document.getElementById("removeHistBttn").style.display = "none";
		document.getElementById("weeklyControls").style.display = weekly ? "" : "none";
		document.getElementById("weeklyPlots").style.display = weekly ? "" : "none";
		document.getElementById("postProcessingText").innerHTML = weekly
			? "IDR (2004&ndash;2025 hindcasts)" : "cGAN (2018&ndash;2021 Training)";
		// The weekly forecasts are ECMWF IFS only
		const modelSel = document.getElementById("forecastModelSelect");
		if (weekly) {
			modelSel.value = "ECMWF IFS";
			modelSel.setAttribute("disabled", "");
		} else {
			modelSel.removeAttribute("disabled");
		}
	},

	description() {
		return 'The <a href="https://www.ecmwf.int/en/forecasts/about-our-forecasts/sub-seasonal-range-forecasts" target="_blank">ECMWF IFS sub-seasonal range forecast</a>'
			+ " at 1&deg; resolution is averaged over admin&nbsp;1 regions (some small regions are merged) and post-processed with "
			+ '<a href="https://arxiv.org/pdf/1909.03725" target="_blank">isotonic distributional regression (IDR)</a>'
			+ ' trained on <a href="https://gpm.nasa.gov/data/imerg" target="_blank">IMERG</a> v7, giving the chance of each'
			+ " amount of rain over the 7 days starting 0, 1 and 2 weeks after the forecast is made."
			+ " Trained on all hindcasts from 2004&ndash;2025.";
	},

	// Called when "Weekly (7-day)" is picked
	async show() {
		this.setVisible(true);
		document.getElementById("modelDescription").innerHTML = this.description();
		if (!this.initialised) {
			this.initControls();
			this.initialised = true;
		}
		// Start in the country picked on the map view, if it has weekly regions
		const country = document.getElementById("regionSelect").value;
		if (this.regions[country] && !this.regions[country].includes(this.regionName)) {
			this.regionName = this.regions[country][0];
			document.getElementById("weeklyRegionSelect").value = this.regionName;
		}
		try {
			await this.loadDates();
			await this.loadRegionConfig();
			await this.loadForecast();
			await this.drawPlots();
		} catch (err) {
			console.error(err);
			this.clearPlots();
			showLoadingStatus(1, err.message);
		}
	},

	// Called when another accumulation period is picked
	hide() {
		if (this.active) {
			this.setVisible(false);
		}
	},

	initControls() {
		const sel = document.getElementById("weeklyRegionSelect");
		sel.innerHTML = "";
		for (const [country, names] of Object.entries(this.regions)) {
			const group = document.createElement("optgroup");
			group.label = country;
			for (const name of names) {
				const option = document.createElement("option");
				option.value = name;
				option.textContent = name;
				group.appendChild(option);
			}
			sel.appendChild(group);
		}
		sel.value = this.regionName;
		document.getElementById("weeklyValueThreshold").value = roundSF(this.maxRain, 3);
		document.getElementById("weeklyProbabilityThreshold").value = roundSF(this.probability * 100, 4);

		// Enter redraws, as on the map view
		document.addEventListener("keydown", (event) => {
			if (this.active && event.key === "Enter") {
				this.drawPlots();
			}
		});
	},

	async loadRegionConfig() {
		try {
			const response = await fetch(this.dataDir() + "/region_config.json?" + this.dateLoadNumber);
			if (response.ok) {
				this.regionMaskName = (await response.json()).regionMaskName;
			}
		} catch (err) {
			console.log("Using the default weekly region mask: " + err);
		}
	},

	async loadDates() {
		const fileName = this.dataDir() + "/available_dates.json?" + this.dateLoadNumber;
		this.dateLoadNumber = (this.dateLoadNumber + 1) % 10000;
		const response = await fetch(fileName);
		if (!response.ok) {
			throw new Error(`No weekly forecasts available (${fileName.split("?")[0]}: HTTP ${response.status}).`);
		}
		this.availableDates = await response.json();
		this.updateDateMenus();
	},

	// Fill a select menu with values (and optional labels), keeping the current choice if
	// it is still offered, else picking the last one. Returns the value set.
	setMenu(id, values, labels) {
		const sel = document.getElementById(id);
		let value = sel.value;
		sel.innerHTML = "";
		values.forEach((v, i) => {
			const option = document.createElement("option");
			option.value = String(v);
			option.textContent = labels ? labels[i] : String(v);
			sel.appendChild(option);
		});
		const strings = values.map(String);
		if (!strings.includes(value)) {
			value = strings[strings.length - 1];
		}
		sel.value = value;
		return value;
	},

	updateDateMenus() {
		const years = this.availableDates;
		const year = this.setMenu("weeklyInitYearSelect", Object.keys(years));
		const month = this.setMenu("weeklyInitMonthSelect", Object.keys(years[year]));
		const day = this.setMenu("weeklyInitDaySelect", Object.keys(years[year][month]));
		this.leadWeeks = years[year][month][day];

		// Label each lead week with the date its 7 days start
		const init = year + "-" + month.padStart(2, "0") + "-" + day.padStart(2, "0");
		const labels = this.leadWeeks.map((week) => {
			const start = timeOffsetToDate((week - 1) * 24 * 7, init);
			return start.getUTCFullYear()
				+ "-" + String(start.getUTCMonth() + 1).padStart(2, "0")
				+ "-" + String(start.getUTCDate()).padStart(2, "0")
				+ " (+" + (week - 1) + (week == 2 ? " week)" : " weeks)");
		});
		// Default to the first week, the most skilful
		const sel = document.getElementById("weeklyValidSelect");
		if (sel.options.length == 0) {
			this.setMenu("weeklyValidSelect", this.leadWeeks, labels);
			sel.value = String(this.leadWeeks[0]);
		} else {
			this.setMenu("weeklyValidSelect", this.leadWeeks, labels);
		}
	},

	async loadForecast() {
		const year = document.getElementById("weeklyInitYearSelect").value;
		const month = document.getElementById("weeklyInitMonthSelect").value.padStart(2, "0");
		const day = document.getElementById("weeklyInitDaySelect").value.padStart(2, "0");
		const week = document.getElementById("weeklyValidSelect").value;
		const fileName = `${this.dataDir()}/${year}/${year}-${month}-${day}_histogram_${this.regionMaskName}_${week}wklead.nc`;
		if (this.forecast == null) {
			this.forecast = new s2sCountsData();
		}
		await this.forecast.loadS2SForecast(fileName, "ECMWF IFS + IDR 7 day", 24 * 7);
	},

	clearPlots() {
		const canvas = document.getElementById("weeklyHistogramCanvas");
		canvas.getContext("2d").clearRect(0, 0, canvas.width, canvas.height);
	},

	async drawPlots() {
		if (!this.forecast || !this.forecast.dataLoaded) {
			return;
		}
		this.maxRain = Number(document.getElementById("weeklyValueThreshold").value);
		this.probability = document.getElementById("weeklyProbabilityThreshold").value / 100.0;

		const canvas = document.getElementById("weeklyHistogramCanvas");
		const ctx = canvas.getContext("2d");
		ctx.clearRect(0, 0, canvas.width, canvas.height);
		await this.forecast.plotHistogram(ctx, 2, 2, 500, 500, this.maxRain, this.probability,
			this.regionName, "mm/week", new barChartSpecification());
	},

	// Control handlers (onchange/onblur in the page)
	regionSelect() {
		this.regionName = document.getElementById("weeklyRegionSelect").value;
		this.drawPlots();
	},

	async dateSelect() {
		this.updateDateMenus();
		await this.weekSelect();
	},

	async weekSelect() {
		try {
			await this.loadForecast();
			await this.drawPlots();
		} catch (err) {
			console.error(err);
			this.clearPlots();
			showLoadingStatus(1, err.message);
		}
	},

	thresholdInput() {
		this.drawPlots();
	},
};
