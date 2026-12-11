# **Traveler Weather MCP**

## **Overview**

This project is the **final trainee assignment**, focusing on building a **Model Context Protocol (MCP)** tool that provides **weather forecasts for major cities along a travel route**.
The **Meteomatics Weather API** is used as the data source, and the tool is implemented as a **standardized MCP function**.

---

## **Table of Contents**

1. [Objective](#objective)
2. [What is MCP?](#what-is-mcp)
3. [Architecture](#architecture)
4. [Task Requirements](#task-requirements)
5. [Technology Stack](#technology-stack)
6. [Usage](#usage)
7. [Development Steps](#development-steps)
8. [References](#references)

---

## **Objective**

* Build an **MCP tool** to fetch **weather forecasts** (e.g., temperature, wind speed, precipitation) for a travel route.
* Use the **Meteomatics API** with proper authentication and URL formatting.
* Return the results as **structured JSON** for MCP-compatible systems.

---

## **What is MCP?**

The **Model Context Protocol (MCP)** is an open standard for connecting external tools and data sources with AI models.

**Key References:**

* [MCP Introduction](https://modelcontextprotocol.io/introduction)
* [MCP Tools](https://mcp.so/)

---

## **Architecture**

The project consists of the following components:

1. **City Geocoding** – Converts city names into latitude/longitude coordinates (using `geopy` or a predefined dictionary).
2. **Meteomatics API Client** – Builds API requests and fetches weather data.
3. **MCP Server** – Exposes a standardized MCP function to return structured results.

---

## **Task Requirements**

### **Inputs**

* **Travel Route** – A list of city names (e.g., `["Riyadh", "Taif", "Mecca", "Jeddah"]`).
* **Forecast Time** – A timestamp in ISO 8601 format (e.g., `2025‑07‑26T12:00:00Z`).

### **Processing**

1. **Geocode each city** to `lat,lon`.
2. **Call Meteomatics API** for each city using:

   ```
   https://api.meteomatics.com/{start_time}--{end_time}:{interval}/{parameters}/{lat},{lon}+{lat},{lon}/{format}?model={model}
   ```

   Example:

   ```
   https://api.meteomatics.com/2025-07-18T20:50:00.000+03:00--2025-07-28T20:50:00.000+03:00:PT1H/t_2m:C,precip_1h:mm,wind_dir_10m:d,wind_speed_10m:ms/24.638916,46.7160104+21.5504432,39.1742363+21.420847,39.826869/csv?model=mix

   ```
3. **Parse and structure** the response into a JSON output.

---

## **Technology Stack**

* **MCP** – Standardized tool protocol.
* **Python 3.11+**
* **FastAPI or Flask** – REST API framework.
* **Meteomatics API** – Weather data provider.
---


## **Usage**

**Example API Call for Riyadh:**

```http
https://api.meteomatics.com/2025-07-26T12:00:00Z/t_2m:C,wind_speed_10m:ms/24.7136,46.6753/json
```

---

## **Development Steps**

1. **Learn MCP** – Review the introduction and tools documentation.
2. **Explore Meteomatics API** – Understand parameters and authentication.
3. **Implement MCP Tool** – Code the geocoding, API calls, and JSON structuring.
4. **Test with Sample Routes** – Validate data for cities like `["Riyadh", "Taif", "Mecca", "Jeddah"]`.
5. **Verify Output** – Check coordinates and forecast accuracy.

---

## **References**

* [MCP Introduction](https://modelcontextprotocol.io/introduction)
* [MCP Tools](https://mcp.so/)
* [Meteomatics API Documentation](https://www.meteomatics.com/en/api/getting-started/)
* [Weather API Tutorial](https://www.youtube.com/watch?v=IzmST1Lht3c)
