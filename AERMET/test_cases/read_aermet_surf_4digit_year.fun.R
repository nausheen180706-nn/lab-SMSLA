

#function to read AERMET fortran surface file

read_aermet_surf_4digit_year.fun <- function(infile){
  
  wd <- c(4,3,3,4,3,7,7,7,7,6,6,9,8,7,7,8,7,7,7,7,6,7,7,7,6,7,8)
  
  var_name <- c("year","month","day","jday","hour","sens_h_flux","ustar","wstar",
                "VPTG","conv_mix_h","mech_mix_h","MO_l","z0","Bowen_r","albedo",
                "wind_s","wind_d","wind_h","temp","temp_h","precip_code","precip_amt",
                "rel_hum","press","cloud_cov","WSADJ","subs")
  
  #read in data, remove extra rows
  met_data <- read.fwf(infile,wd,skip=1,col.names=var_name)
  
  return(met_data)
  
}