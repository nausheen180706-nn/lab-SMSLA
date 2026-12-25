##  cmp_met_aermet_test_suite.R
##  December 08, 2017
##

##
##  Read AERMET .SFC files for all cases from two model versions and
##  loop through cases to create model comparison plots for each case.
##

##
##  Load R packages
##
library(ggplot2)
require(gridExtra)

##
##  Setup working directory, input files, output plots directory, and suite of test cases for 
##  the two model versions to be compared.  Source "read_aermet_suf.fun.R"
##  to read in .SFC files and define variable names.
##

setwd("C:/Users/jthurman/OneDrive - Environmental Protection Agency (EPA)/Documents/aermet_26135/aermet_test_cases/")

##  Define output directory for case 1
data_dir1 <- "C:/Users/jthurman/OneDrive - Environmental Protection Agency (EPA)/Documents/aermet_26135/aermet_test_cases/aermet_ustar_testcases_24142/output_files/"
data_name1 <-"24142_ustar"

##  Define output directory for case 2
data_dir2 <- "C:/Users/jthurman/OneDrive - Environmental Protection Agency (EPA)/Documents/aermet_26135/aermet_test_cases/aermet_ustar_testcases_26135/output_files/"
data_name2 <-"26135_ustar"

##  Define plots directory
plots_dir <- "C:/Users/jthurman/OneDrive - Environmental Protection Agency (EPA)/Documents/aermet_26135/aermet_test_cases/aermet_plots_24142_26135_ustar/"

##
##  END USER INPUT SECTION
########################################################################################################################
##
source("read_aermet_surf.fun.R")
source("read_aermet_surf_4digit_year.fun.R")
#
#  Define AERMET test cases
# 
cases <- c("AERMET2","ANCH-99","cordero","EX01_MP","EX03_MP","EX05_MP4","HOUSTON",
           "LOVETT","MCR","PIT_2000_1MIN-ASOS_ADJ","PVD_2005_1MIN-ASOS_ADJ","PVD_2005_1MIN-ASOS_NOADJ",
           "PVD_2005_NO1MIN-ASOS_ADJ","PVD_2005_NO1MIN-ASOS_NOADJ","SALEM_86-90","MMIF_AERMET_2018_96_64",
           "MMIF_AERMET_2018_96_64_OL","MMIF_AERMET_2018_104_133","case_1_feb")

#
#  Loop through AERMET test cases and create plots of defined parameters
#
for (i in 1:length(cases)){
        
        print(cases[i])
        
        case1_data <- paste(data_dir1,cases[i],".SFC",sep="")
        case1_data <- read_aermet_surf.fun(case1_data)
        
        case2_data <- paste(data_dir2,cases[i],".SFC",sep="")
        case2_data <- read_aermet_surf_4digit_year.fun(case2_data)
        case2_data$year<-case2_data$year-(as.integer(case2_data$year/100)*100)
        
        comb_data <- merge(case1_data,case2_data,
                           by = c("year","month","day","jday","hour"),
                           suffixes = c(".1",".2"),all = T)
        
        rm(case1_data,case2_data)
        
        #set NA aermet values to NA for R
        comb_data$wind_s.1[which(comb_data$wind_s.1 == 999)] <- NA
        comb_data$wind_s.2[which(comb_data$wind_s.2 == 999)] <- NA
        comb_data$VPTG.1[which(comb_data$VPTG.1 == -9)] <- NA
        comb_data$VPTG.2[which(comb_data$VPTG.2 == -9)] <- NA
        comb_data$MO_l.1[which(comb_data$MO_l.1 == -99999)] <- NA
        comb_data$MO_l.2[which(comb_data$MO_l.2 == -99999)] <- NA
        comb_data$MO_l.1[which(comb_data$MO_l.1 == 99999)] <- NA
        comb_data$MO_l.2[which(comb_data$MO_l.2 == 99999)] <- NA
        comb_data$sens_h_flux.1[which(comb_data$sens_h_flux.1 == -999)] <- NA
        comb_data$sens_h_flux.2[which(comb_data$sens_h_flux.2 == -999)] <- NA
        
        ptitle <- paste(cases[i],"Wind Speed",sep = " - ")
        comp_ws <- ggplot() + 
                geom_point(data=comb_data,aes(x=wind_s.1,y=wind_s.2)) +
                xlab(data_name1) + ylab(data_name2) + ggtitle(ptitle) +
                geom_abline(slope = 1, intercept = 0,na.rm = FALSE, show.legend = NA)+
                ylim(c(0, NA)) + xlim(c(0, NA)) 
        
        ptitle <- paste(cases[i],"VPTG",sep = " - ")
        comp_vptg <- ggplot() + 
                geom_point(data=comb_data,aes(x=VPTG.1,y=VPTG.2)) +
                xlab(data_name1) + ylab(data_name2) + ggtitle(ptitle) +
                geom_abline(slope = 1, intercept = 0,na.rm = FALSE, show.legend = NA)
        
        ptitle <- paste(cases[i],"ustar",sep = " - ")
        comp_ustar <- ggplot() + 
                geom_point(data=comb_data,aes(x=ustar.1,y=ustar.2)) +
                xlab(data_name1) + ylab(data_name2) + ggtitle(ptitle) +
                geom_abline(slope = 1, intercept = 0,na.rm = FALSE, show.legend = NA)+
                ylim(c(0, NA)) + xlim(c(0, NA)) 
        
        ptitle <- paste(cases[i],"sens_h_flux",sep = " - ")
        comp_shf <- ggplot() + 
                geom_point(data=comb_data,aes(x=sens_h_flux.1,y=sens_h_flux.2)) +
                xlab(data_name1) + ylab(data_name2) + ggtitle(ptitle) +
                geom_abline(slope = 1, intercept = 0,na.rm = FALSE, show.legend = NA) 
        
        ptitle <- paste(cases[i],"mech mix hgt",sep = " - ")
        comp_mech_mix_h <- ggplot() + 
                geom_point(data=comb_data,aes(x=mech_mix_h.1,y=mech_mix_h.2)) +
                xlab(data_name1) + ylab(data_name2) + ggtitle(ptitle) +
                geom_abline(slope = 1, intercept = 0,na.rm = FALSE, show.legend = NA) +
                ylim(c(0, NA)) + xlim(c(0, NA)) 
        
        ptitle <- paste(cases[i],"MO-l",sep = " - ")
        comp_MO_l <- ggplot() + 
                geom_point(data=comb_data,aes(x=MO_l.1,y=MO_l.2)) +
                xlab(data_name1) + ylab(data_name2) + ggtitle(ptitle) +
                geom_abline(slope = 1, intercept = 0,na.rm = FALSE, show.legend = NA) +
                ylim(c(-8888,8888)) + xlim(c(-8888,8888))
        
        ##
        ## Check if "plots" directory exists; create if does not exist.
        ##
        if(!dir.exists(plots_dir)) {
                dir.create(plots_dir)
        }

        fname <- paste(plots_dir,"/",cases[i],".png",sep="")
        png(filename=fname,height=8,width=11,units="in",res=200)
        grid.arrange(comp_ws,comp_vptg,comp_ustar,comp_shf,comp_mech_mix_h,comp_MO_l,nrow=2)
        dev.off()
        
}